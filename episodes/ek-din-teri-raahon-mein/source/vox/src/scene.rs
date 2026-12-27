// Scene: voxel models (8^3 bricks with per-voxel appear/vanish times), boxes, instances, BVH, traversal.
#![allow(dead_code)]
use crate::math::*;
use std::io::Read;

pub const NEVER: u16 = 65535;

pub struct Model {
    pub dims: [i32; 3],
    pub bd: [i32; 3],
    pub bricks: Vec<u32>, // 0 = empty, else 1 + slot
    pub mats: Vec<u16>,   // 512 per slot
    pub app: Vec<u16>,    // 512 per slot, or empty
    pub van: Vec<u16>,    // 512 per slot, or empty
    pub s_app_min: Vec<u16>,
    pub s_van_max: Vec<u16>,
    pub s_app_max: Vec<u16>,
    pub s_van_min: Vec<u16>,
    pub occ: Vec<u64>, // 8 words (512 bits) per slot
    pub has_app: bool,
    pub has_van: bool,
    pub nvox: usize,
    pub org: [i32; 3], // lattice offset of voxel (0,0,0) (for stable colour jitter across parts)
    pub bdist: Vec<u8>, // Chebyshev distance (in bricks) to the nearest non-empty brick, capped
}

/// Chebyshev distance transform over the brick grid (two-pass chamfer with 26-neighbourhood).
fn brick_distance(bricks: &[u32], bd: [i32; 3]) -> Vec<u8> {
    let (nx, ny, nz) = (bd[0] as usize, bd[1] as usize, bd[2] as usize);
    let idx = |x: usize, y: usize, z: usize| (z * ny + y) * nx + x;
    let mut d = vec![255u8; nx * ny * nz];
    for i in 0..bricks.len() {
        if bricks[i] != 0 {
            d[i] = 0;
        }
    }
    // separable L-inf distance: run 1D min-filters iteratively (3 passes of forward/backward per axis)
    for _ in 0..1 {
        for z in 0..nz {
            for y in 0..ny {
                for x in 1..nx {
                    let a = d[idx(x - 1, y, z)].saturating_add(1);
                    if a < d[idx(x, y, z)] { d[idx(x, y, z)] = a; }
                }
                for x in (0..nx - 1).rev() {
                    let a = d[idx(x + 1, y, z)].saturating_add(1);
                    if a < d[idx(x, y, z)] { d[idx(x, y, z)] = a; }
                }
            }
        }
        // after x-pass d = distance along x; L-inf combine: max over axes of 1D distances isn't exact for
        // Chebyshev, but the iterated min of (neighbour + 1) along each axis with the previous values gives
        // the L-inf distance for separable passes when each pass takes min over the window. Use window pass:
        for z in 0..nz {
            for x in 0..nx {
                for y in 1..ny {
                    let a = d[idx(x, y - 1, z)].saturating_add(1);
                    let b = d[idx(x, y, z)];
                    let _ = a;
                    let _ = b;
                }
            }
        }
    }
    // exact L-inf: d_inf(p) = min over q non-empty of max(|dx|,|dy|,|dz|). Compute by separable
    // min-plus with box windows: f1 = min over x-window of size 2r+1 ... do it via growing radius instead.
    let mut out = vec![0u8; nx * ny * nz];
    let mut occ: Vec<bool> = bricks.iter().map(|&b| b != 0).collect();
    let cap = 12u8;
    let mut r = 0u8;
    // out = r for cells that become occupied when dilating by r (Chebyshev dilation = separable box max)
    let mut assigned: Vec<bool> = occ.clone();
    while r < cap {
        r += 1;
        // dilate occ by 1 in L-inf (separable: x, then y, then z)
        let mut t1 = occ.clone();
        for z in 0..nz { for y in 0..ny { for x in 0..nx {
            if occ[idx(x, y, z)] { continue; }
            if (x > 0 && occ[idx(x - 1, y, z)]) || (x + 1 < nx && occ[idx(x + 1, y, z)]) { t1[idx(x, y, z)] = true; }
        }}}
        let mut t2 = t1.clone();
        for z in 0..nz { for y in 0..ny { for x in 0..nx {
            if t1[idx(x, y, z)] { continue; }
            if (y > 0 && t1[idx(x, y - 1, z)]) || (y + 1 < ny && t1[idx(x, y + 1, z)]) { t2[idx(x, y, z)] = true; }
        }}}
        let mut t3 = t2.clone();
        for z in 0..nz { for y in 0..ny { for x in 0..nx {
            if t2[idx(x, y, z)] { continue; }
            if (z > 0 && t2[idx(x, y, z - 1)]) || (z + 1 < nz && t2[idx(x, y, z + 1)]) { t3[idx(x, y, z)] = true; }
        }}}
        let mut changed = false;
        for i in 0..t3.len() {
            if t3[i] && !assigned[i] {
                assigned[i] = true;
                out[i] = r;
                changed = true;
            }
        }
        occ = t3;
        if !changed { break; }
    }
    for i in 0..out.len() {
        if !assigned[i] { out[i] = cap; }
    }
    let _ = d;
    out
}

impl Model {
    #[inline(always)]
    pub fn get(&self, x: i32, y: i32, z: i32, tms: u16) -> u16 {
        if x < 0 || y < 0 || z < 0 || x >= self.dims[0] || y >= self.dims[1] || z >= self.dims[2] {
            return 0;
        }
        let bi = ((z >> 3) * self.bd[1] + (y >> 3)) * self.bd[0] + (x >> 3);
        let s = self.bricks[bi as usize];
        if s == 0 {
            return 0;
        }
        let sl = (s - 1) as usize;
        let li = (((z & 7) << 6) | ((y & 7) << 3) | (x & 7)) as usize;
        if (self.occ[sl * 8 + (li >> 6)] >> (li & 63)) & 1 == 0 {
            return 0;
        }
        let o = sl * 512 + li;
        let m = self.mats[o];
        if self.has_app && self.s_app_max[sl] > tms && self.app[o] > tms {
            return 0;
        }
        if self.has_van && self.s_van_min[sl] <= tms && self.van[o] <= tms {
            return 0;
        }
        m
    }
}

pub fn read_models(path: &str) -> Vec<Model> {
    let mut f = std::fs::File::open(path).unwrap_or_else(|e| panic!("open {}: {}", path, e));
    let mut buf = Vec::new();
    f.read_to_end(&mut buf).unwrap();
    let mut p = 0usize;
    let rd32 = |p: &mut usize| -> u32 {
        let v = u32::from_le_bytes([buf[*p], buf[*p + 1], buf[*p + 2], buf[*p + 3]]);
        *p += 4;
        v
    };
    let magic = rd32(&mut p);
    assert!(magic == 0x314d5856 || magic == 0x324d5856, "bad models magic");
    let v2 = magic == 0x324d5856;
    let n = rd32(&mut p) as usize;
    let mut out = Vec::with_capacity(n);
    for _ in 0..n {
        let dx = rd32(&mut p) as i32;
        let dy = rd32(&mut p) as i32;
        let dz = rd32(&mut p) as i32;
        let flags = rd32(&mut p);
        let cnt = rd32(&mut p) as usize;
        let org = if v2 {
            [rd32(&mut p) as i32, rd32(&mut p) as i32, rd32(&mut p) as i32]
        } else {
            [0, 0, 0]
        };
        let rd16arr = |p: &mut usize| -> Vec<u16> {
            let mut v = Vec::with_capacity(cnt);
            for i in 0..cnt {
                let o = *p + 2 * i;
                v.push(u16::from_le_bytes([buf[o], buf[o + 1]]));
            }
            *p += 2 * cnt;
            v
        };
        let xs = rd16arr(&mut p);
        let ys = rd16arr(&mut p);
        let zs = rd16arr(&mut p);
        let ms = rd16arr(&mut p);
        let ap = if flags & 1 != 0 { Some(rd16arr(&mut p)) } else { None };
        let vn = if flags & 2 != 0 { Some(rd16arr(&mut p)) } else { None };
        let bd = [(dx + 7) >> 3, (dy + 7) >> 3, (dz + 7) >> 3];
        let nb = (bd[0] * bd[1] * bd[2]) as usize;
        let mut bricks = vec![0u32; nb];
        let mut nslots = 0u32;
        for i in 0..cnt {
            let (x, y, z) = (xs[i] as i32, ys[i] as i32, zs[i] as i32);
            let bi = (((z >> 3) * bd[1] + (y >> 3)) * bd[0] + (x >> 3)) as usize;
            bricks[bi] = 1;
        }
        for bi in 0..nb {
            if bricks[bi] != 0 {
                nslots += 1;
                bricks[bi] = nslots;
            }
        }
        let ns = nslots as usize;
        let mut mats = vec![0u16; ns * 512];
        let mut app = if ap.is_some() { vec![0u16; ns * 512] } else { Vec::new() };
        let mut van = if vn.is_some() { vec![NEVER; ns * 512] } else { Vec::new() };
        let mut s_app_min = vec![NEVER; ns];
        let mut s_van_max = vec![0u16; ns];
        let mut s_app_max = vec![0u16; ns];
        let mut s_van_min = vec![NEVER; ns];
        let mut occ = vec![0u64; ns * 8];
        for i in 0..cnt {
            let (x, y, z) = (xs[i] as i32, ys[i] as i32, zs[i] as i32);
            let bi = (((z >> 3) * bd[1] + (y >> 3)) * bd[0] + (x >> 3)) as usize;
            let s = (bricks[bi] - 1) as usize;
            let o = s * 512 + (((z & 7) << 6) | ((y & 7) << 3) | (x & 7)) as usize;
            mats[o] = ms[i];
            let a = ap.as_ref().map(|v| v[i]).unwrap_or(0);
            let w = vn.as_ref().map(|v| v[i]).unwrap_or(NEVER);
            if let Some(_) = ap {
                app[o] = a;
            }
            if let Some(_) = vn {
                van[o] = w;
            }
            s_app_min[s] = s_app_min[s].min(a);
            s_van_max[s] = s_van_max[s].max(w);
            s_app_max[s] = s_app_max[s].max(a);
            s_van_min[s] = s_van_min[s].min(w);
            let li = (((z & 7) << 6) | ((y & 7) << 3) | (x & 7)) as usize;
            if ms[i] != 0 {
                occ[s * 8 + (li >> 6)] |= 1u64 << (li & 63);
            }
        }
        let bdist = brick_distance(&bricks, bd);
        out.push(Model {
            dims: [dx, dy, dz],
            bd,
            bdist,
            bricks,
            mats,
            app,
            van,
            s_app_min,
            s_van_max,
            s_app_max,
            s_van_min,
            occ,
            has_app: ap.is_some(),
            has_van: vn.is_some(),
            nvox: cnt,
            org,
        });
    }
    out
}

#[derive(Clone, Copy, Debug)]
pub struct Mat {
    pub albedo: V3,
    pub emit: V3,
    pub kind: u32, // 0 diffuse, 1 emissive, 2 metal, 3 gloss, 4 water, 5 foliage, 6 painted(unlit-ish)
    pub rough: f32,
    pub jitter: f32,
    pub spec: f32,
    pub bevel: f32,
}

pub fn read_materials(path: &str) -> Vec<Mat> {
    let s = std::fs::read_to_string(path).unwrap();
    let v: serde_json::Value = serde_json::from_str(&s).unwrap();
    let mut out = Vec::new();
    for m in v.as_array().unwrap() {
        let g = |k: &str, d: f32| m.get(k).and_then(|x| x.as_f64()).map(|x| x as f32).unwrap_or(d);
        let g3 = |k: &str, d: V3| {
            m.get(k)
                .and_then(|x| x.as_array())
                .map(|a| v3(a[0].as_f64().unwrap() as f32, a[1].as_f64().unwrap() as f32, a[2].as_f64().unwrap() as f32))
                .unwrap_or(d)
        };
        let a = g3("albedo", v3(0.5, 0.5, 0.5));
        out.push(Mat {
            albedo: v3(srgb_to_lin(a.x), srgb_to_lin(a.y), srgb_to_lin(a.z)),
            emit: g3("emit", V3::ZERO),
            kind: g("kind", 0.0) as u32,
            rough: g("rough", 0.5),
            jitter: g("jitter", 0.06),
            spec: g("spec", 0.0),
            bevel: g("bevel", 0.14),
        });
    }
    out
}

pub const F_NOSHADOW: u32 = 1;
pub const F_NOCAM: u32 = 2;
pub const F_SLERP: u32 = 4;
pub const F_NOBEVEL: u32 = 8;

#[derive(Clone, Copy)]
pub struct Prim {
    pub kind: u32, // 0 model, 1 box
    pub id: u32,   // model index or material
    pub flags: u32,
    pub xf0: Xf,
    pub xf1: Xf,
    pub moving: bool,
    pub clip: [f32; 4], // world plane n.p + d >= 0 keeps; n == 0 -> none
    pub bounds: Aabb,
    pub app: u16,
    pub van: u16,
}

impl Prim {
    #[inline(always)]
    pub fn xf_at(&self, tau: f32) -> Xf {
        if self.moving {
            self.xf0.lerp(&self.xf1, tau, self.flags & F_SLERP != 0)
        } else {
            self.xf0
        }
    }
}

#[derive(Clone, Copy, Default)]
pub struct Env {
    pub sun_dir: V3,
    pub sun_rgb: V3,
    pub sun_ang: f32,
    pub zenith: V3,
    pub horizon: V3,
    pub ground: V3,
    pub glow: V3,
    pub haze: V3,
    pub haze_dens: f32,
    pub haze_falloff: f32,
    pub haze_h0: f32,
    pub cloud: [f32; 4],
    pub exposure: f32,
    pub sky_scale: f32,
}

#[derive(Clone, Copy)]
pub struct Light {
    pub pos: V3,
    pub rgb: V3,
    pub radius: f32,
}

#[derive(Clone, Copy, Default)]
pub struct Portal {
    pub enabled: bool,
    pub c: V3,
    pub u: V3,
    pub v: V3,
    pub n: V3,
    pub q: Quat0,
    pub t: V3,
    pub has2: bool,
    pub t2: V3,
}

#[derive(Clone, Copy, Debug)]
pub struct Quat0(pub Quat);
impl Default for Quat0 {
    fn default() -> Self {
        Quat0(Quat::ID)
    }
}

pub struct Camera {
    pub space: u32,
    pub p0: V3,
    pub q0: Quat,
    pub p1: V3,
    pub q1: Quat,
    pub fovy: f32,
    pub aperture: f32,
    pub focus: f32,
}

pub struct Space {
    pub prims: Vec<Prim>,
    pub bvh: Bvh,
    pub lights: Vec<Light>,
    pub env: Env,
    pub skylut: Vec<V3>, // diffuse-sky radiance table (no sun disk, no clouds), 256 x 128 lat-long
}

pub struct Frame {
    pub time: f32,
    pub shutter: f32,
    pub cam: Camera,
    pub spaces: Vec<Space>,
    pub portal: Portal,
}

struct Rd<'a> {
    b: &'a [u8],
    p: usize,
}
impl<'a> Rd<'a> {
    fn u(&mut self) -> u32 {
        let v = u32::from_le_bytes([self.b[self.p], self.b[self.p + 1], self.b[self.p + 2], self.b[self.p + 3]]);
        self.p += 4;
        v
    }
    fn f(&mut self) -> f32 {
        f32::from_bits(self.u())
    }
    fn v(&mut self) -> V3 {
        let x = self.f();
        let y = self.f();
        let z = self.f();
        v3(x, y, z)
    }
    fn q(&mut self) -> Quat {
        let x = self.f();
        let y = self.f();
        let z = self.f();
        let w = self.f();
        let l = (x * x + y * y + z * z + w * w).sqrt().max(1e-20);
        Quat { x: x / l, y: y / l, z: z / l, w: w / l }
    }
}

pub fn model_local_bounds(m: &Model) -> Aabb {
    Aabb { lo: V3::ZERO, hi: v3(m.dims[0] as f32, m.dims[1] as f32, m.dims[2] as f32) }
}

fn xf_bounds(xf: &Xf, lb: &Aabb) -> Aabb {
    let mut b = Aabb::EMPTY;
    for i in 0..8 {
        let p = v3(
            if i & 1 != 0 { lb.hi.x } else { lb.lo.x },
            if i & 2 != 0 { lb.hi.y } else { lb.lo.y },
            if i & 4 != 0 { lb.hi.z } else { lb.lo.z },
        );
        b.grow(xf.to_world(p));
    }
    b
}

pub fn read_frame(path: &str, models: &[Model]) -> Frame {
    let buf = std::fs::read(path).unwrap_or_else(|e| panic!("open {}: {}", path, e));
    let mut r = Rd { b: &buf, p: 0 };
    assert_eq!(r.u(), 0x31465856, "bad frame magic");
    let time = r.f();
    let shutter = r.f();
    let cam = Camera {
        space: r.u(),
        p0: r.v(),
        q0: r.q(),
        p1: r.v(),
        q1: r.q(),
        fovy: r.f(),
        aperture: r.f(),
        focus: r.f(),
    };
    let mut envs = Vec::new();
    for _ in 0..2 {
        let mut e = Env::default();
        e.sun_dir = r.v().norm();
        e.sun_rgb = r.v();
        e.sun_ang = r.f();
        e.zenith = r.v();
        e.horizon = r.v();
        e.ground = r.v();
        e.glow = r.v();
        e.haze = r.v();
        e.haze_dens = r.f();
        e.haze_falloff = r.f();
        e.haze_h0 = r.f();
        for i in 0..4 {
            e.cloud[i] = r.f();
        }
        e.exposure = r.f();
        e.sky_scale = r.f();
        envs.push(e);
    }
    let mut portal = Portal::default();
    portal.enabled = r.u() != 0;
    portal.c = r.v();
    portal.u = r.v();
    portal.v = r.v();
    portal.q = Quat0(r.q());
    portal.t = r.v();
    portal.has2 = r.u() != 0;
    portal.t2 = r.v();
    portal.n = portal.u.cross(portal.v).norm();

    let mut prims: [Vec<Prim>; 2] = [Vec::new(), Vec::new()];
    let ni = r.u() as usize;
    for _ in 0..ni {
        let model = r.u();
        let space = r.u() as usize;
        let flags = r.u();
        let mut rdxf = |r: &mut Rd| {
            let q = r.q();
            let t = r.v();
            let s = r.f();
            Xf { q, t, s: V3::splat(s) }
        };
        let xf0 = rdxf(&mut r);
        let xf1 = rdxf(&mut r);
        let clip = [r.f(), r.f(), r.f(), r.f()];
        let m = &models[model as usize];
        let lb = model_local_bounds(m);
        let moving = xf0.q != xf1.q || xf0.t != xf1.t || xf0.s != xf1.s;
        let mut bounds = xf_bounds(&xf0, &lb);
        if moving {
            for k in 1..=4 {
                let xm = xf0.lerp(&xf1, k as f32 / 4.0, flags & F_SLERP != 0);
                bounds = bounds.union(&xf_bounds(&xm, &lb));
            }
        }
        prims[space].push(Prim { kind: 0, id: model, flags, xf0, xf1, moving, clip, bounds, app: 0, van: NEVER });
    }
    let nb = r.u() as usize;
    let lb = Aabb { lo: V3::splat(-0.5), hi: V3::splat(0.5) };
    for _ in 0..nb {
        let mat = r.u();
        let space = r.u() as usize;
        let flags = r.u();
        let win = r.u();
        let size = r.v();
        let q0 = r.q();
        let t0 = r.v();
        let q1 = r.q();
        let t1 = r.v();
        let clip = [r.f(), r.f(), r.f(), r.f()];
        let xf0 = Xf { q: q0, t: t0, s: size };
        let xf1 = Xf { q: q1, t: t1, s: size };
        let moving = q0 != q1 || t0 != t1;
        let mut bounds = xf_bounds(&xf0, &lb);
        if moving {
            for k in 1..=2 {
                let xm = xf0.lerp(&xf1, k as f32 / 2.0, false);
                bounds = bounds.union(&xf_bounds(&xm, &lb));
            }
        }
        let app = (win & 0xffff) as u16;
        let van = (win >> 16) as u16;
        let van = if van == 0 { NEVER } else { van };
        prims[space].push(Prim { kind: 1, id: mat, flags, xf0, xf1, moving, clip, bounds, app, van });
    }
    let mut lights: [Vec<Light>; 2] = [Vec::new(), Vec::new()];
    let nl = r.u() as usize;
    for _ in 0..nl {
        let space = r.u() as usize;
        let pos = r.v();
        let rgb = r.v();
        let radius = r.f();
        lights[space].push(Light { pos, rgb, radius });
    }
    let [p0, p1] = prims;
    let [l0, l1] = lights;
    let mut spaces = Vec::new();
    for (i, (p, l)) in [(p0, l0), (p1, l1)].into_iter().enumerate() {
        let bounds: Vec<Aabb> = p.iter().map(|x| x.bounds).collect();
        let bvh = Bvh::build(&bounds);
        spaces.push(Space { prims: p, bvh, lights: l, env: envs[i], skylut: Vec::new() });
    }
    Frame { time, shutter, cam, spaces, portal }
}

// ---------------------------------------------------------------- BVH
#[derive(Clone, Copy)]
pub struct Node {
    pub lo: V3,
    pub hi: V3,
    pub first: u32, // leaf: first index; interior: left child
    pub count: u32, // 0 = interior
}

pub struct Bvh {
    pub nodes: Vec<Node>,
    pub idx: Vec<u32>,
}

impl Bvh {
    pub fn build(bounds: &[Aabb]) -> Bvh {
        let n = bounds.len();
        let mut idx: Vec<u32> = (0..n as u32).collect();
        let cent: Vec<V3> = bounds.iter().map(|b| b.center()).collect();
        let mut nodes: Vec<Node> = Vec::with_capacity(2 * n.max(1));
        nodes.push(Node { lo: V3::ZERO, hi: V3::ZERO, first: 0, count: n as u32 });
        if n == 0 {
            nodes[0].lo = V3::splat(1e30);
            nodes[0].hi = V3::splat(-1e30);
            return Bvh { nodes, idx };
        }
        let mut stack = vec![0usize];
        while let Some(ni) = stack.pop() {
            let first = nodes[ni].first as usize;
            let count = nodes[ni].count as usize;
            let mut bb = Aabb::EMPTY;
            let mut cb = Aabb::EMPTY;
            for &i in &idx[first..first + count] {
                bb = bb.union(&bounds[i as usize]);
                cb.grow(cent[i as usize]);
            }
            nodes[ni].lo = bb.lo;
            nodes[ni].hi = bb.hi;
            if count <= 2 {
                continue;
            }
            // binned SAH
            const NB: usize = 16;
            let ext = cb.hi - cb.lo;
            let mut best = (f32::INFINITY, 0usize, 0usize);
            for axis in 0..3 {
                let e = ext.get(axis);
                if e <= 1e-9 {
                    continue;
                }
                let mut bin_b = [Aabb::EMPTY; NB];
                let mut bin_c = [0usize; NB];
                let k = NB as f32 / e;
                for &i in &idx[first..first + count] {
                    let c = cent[i as usize].get(axis);
                    let bi = (((c - cb.lo.get(axis)) * k) as usize).min(NB - 1);
                    bin_c[bi] += 1;
                    bin_b[bi] = bin_b[bi].union(&bounds[i as usize]);
                }
                let mut la = [0f32; NB];
                let mut lc = [0usize; NB];
                let mut acc = Aabb::EMPTY;
                let mut cc = 0;
                for b in 0..NB {
                    acc = acc.union(&bin_b[b]);
                    cc += bin_c[b];
                    la[b] = acc.area();
                    lc[b] = cc;
                }
                let mut acc = Aabb::EMPTY;
                let mut cc = 0;
                for b in (1..NB).rev() {
                    acc = acc.union(&bin_b[b]);
                    cc += bin_c[b];
                    let cost = la[b - 1] * lc[b - 1] as f32 + acc.area() * cc as f32;
                    if cost < best.0 && lc[b - 1] > 0 && cc > 0 {
                        best = (cost, axis, b);
                    }
                }
            }
            let leaf_cost = bb.area() * count as f32;
            if best.0.is_infinite() || (best.0 >= leaf_cost && count <= 6) {
                if best.0.is_infinite() && count > 6 {
                    // all centroids equal: split in half
                    let mid = count / 2;
                    let l = nodes.len();
                    nodes.push(Node { lo: V3::ZERO, hi: V3::ZERO, first: first as u32, count: mid as u32 });
                    nodes.push(Node { lo: V3::ZERO, hi: V3::ZERO, first: (first + mid) as u32, count: (count - mid) as u32 });
                    nodes[ni].first = l as u32;
                    nodes[ni].count = 0;
                    stack.push(l);
                    stack.push(l + 1);
                }
                continue;
            }
            let (_, axis, split) = best;
            let e = ext.get(axis);
            let k = NB as f32 / e;
            let lo_a = cb.lo.get(axis);
            // partition
            let mut i = first;
            let mut j = first + count;
            while i < j {
                let c = cent[idx[i] as usize].get(axis);
                let bi = (((c - lo_a) * k) as usize).min(NB - 1);
                if bi < split {
                    i += 1;
                } else {
                    j -= 1;
                    idx.swap(i, j);
                }
            }
            let lcount = i - first;
            if lcount == 0 || lcount == count {
                continue;
            }
            let l = nodes.len();
            nodes.push(Node { lo: V3::ZERO, hi: V3::ZERO, first: first as u32, count: lcount as u32 });
            nodes.push(Node { lo: V3::ZERO, hi: V3::ZERO, first: i as u32, count: (count - lcount) as u32 });
            nodes[ni].first = l as u32;
            nodes[ni].count = 0;
            stack.push(l);
            stack.push(l + 1);
        }
        Bvh { nodes, idx }
    }
}

// ---------------------------------------------------------------- tracing
#[derive(Clone, Copy)]
pub struct Ray {
    pub o: V3,
    pub d: V3,
    pub tau: f32, // shutter fraction 0..1
    pub tms: u16, // scene time ms (for appear/vanish)
}

#[derive(Clone, Copy)]
pub struct Hit {
    pub t: f32,
    pub prim: u32,
    pub axis: u32,
    pub neg: bool, // local normal = -e_axis if true, +e_axis otherwise
    pub vox: [i32; 3],
    pub mat: u16,
    pub lp: V3, // local hit point
}

#[inline(always)]
fn argmin3(a: [f32; 3]) -> usize {
    if a[0] < a[1] {
        if a[0] < a[2] {
            0
        } else {
            2
        }
    } else if a[1] < a[2] {
        1
    } else {
        2
    }
}

/// Two-level DDA through a voxel model in local voxel coordinates.
/// Returns (t, axis, neg, voxel, mat).
#[inline(always)]
pub fn trace_model(
    m: &Model,
    o: V3,
    d: V3,
    tmin: f32,
    tmax: f32,
    tms: u16,
    clip: Option<(V3, f32, V3, V3)>, // (n, dd, world origin, world dir)
) -> Option<(f32, u32, bool, [i32; 3], u16)> {
    let inv = safe_inv(d);
    let dims = v3(m.dims[0] as f32, m.dims[1] as f32, m.dims[2] as f32);
    // slab with entry axis
    let mut tn = f32::NEG_INFINITY;
    let mut tf = f32::INFINITY;
    let mut eaxis = 0usize;
    for a in 0..3 {
        let t1 = (0.0 - o.get(a)) * inv.get(a);
        let t2 = (dims.get(a) - o.get(a)) * inv.get(a);
        let (lo, hi) = if t1 < t2 { (t1, t2) } else { (t2, t1) };
        if lo > tn {
            tn = lo;
            eaxis = a;
        }
        tf = tf.min(hi);
    }
    let mut t0 = tn;
    if t0 < tmin {
        t0 = tmin;
        // origin inside: entry axis = dominant direction
        let ad = d.abs();
        eaxis = if ad.x > ad.y && ad.x > ad.z { 0 } else if ad.y > ad.z { 1 } else { 2 };
    }
    let t1 = tf.min(tmax);
    if t0 > t1 {
        return None;
    }
    let step = [
        if d.x > 0.0 { 1 } else { -1 },
        if d.y > 0.0 { 1 } else { -1 },
        if d.z > 0.0 { 1 } else { -1 },
    ];
    let p = o + d * t0;
    let mut b = [0i32; 3];
    for a in 0..3 {
        let mut c = (p.get(a) / 8.0).floor() as i32;
        c = c.clamp(0, m.bd[a] - 1);
        b[a] = c;
    }
    if tn >= tmin {
        // entering through the face of eaxis: fix brick coordinate exactly
        b[eaxis] = if step[eaxis] > 0 { 0 } else { m.bd[eaxis] - 1 };
    }
    let mut tnext = [0f32; 3];
    let mut tdel = [0f32; 3];
    for a in 0..3 {
        let da = d.get(a);
        let ia = inv.get(a);
        if da > 0.0 {
            tnext[a] = (((b[a] + 1) * 8) as f32 - o.get(a)) * ia;
            tdel[a] = 8.0 * ia;
        } else if da < 0.0 {
            tnext[a] = ((b[a] * 8) as f32 - o.get(a)) * ia;
            tdel[a] = -8.0 * ia;
        } else {
            tnext[a] = f32::INFINITY;
            tdel[a] = f32::INFINITY;
        }
    }
    let mut tcur = t0;
    let mut axis = eaxis;
    let mut first_brick = tn < tmin; // origin inside model: voxel coords from floor
    loop {
        let bi = ((b[2] * m.bd[1] + b[1]) * m.bd[0] + b[0]) as usize;
        let slot = m.bricks[bi];
        let texit = tnext[0].min(tnext[1]).min(tnext[2]).min(t1);
        if slot != 0 {
            let s = (slot - 1) as usize;
            let vis = (!m.has_app || m.s_app_min[s] <= tms) && (!m.has_van || m.s_van_max[s] > tms);
            if vis {
                // voxel DDA inside brick
                let base = [b[0] * 8, b[1] * 8, b[2] * 8];
                let pe = o + d * tcur;
                let mut v = [0i32; 3];
                for a in 0..3 {
                    let c = pe.get(a).floor() as i32;
                    v[a] = c.clamp(base[a], (base[a] + 7).min(m.dims[a] - 1));
                }
                if !first_brick {
                    v[axis] = if step[axis] > 0 { base[axis] } else { (base[axis] + 7).min(m.dims[axis] - 1) };
                }
                let mut tv = [0f32; 3];
                let mut dv = [0f32; 3];
                for a in 0..3 {
                    let da = d.get(a);
                    let ia = inv.get(a);
                    if da > 0.0 {
                        tv[a] = ((v[a] + 1) as f32 - o.get(a)) * ia;
                        dv[a] = ia;
                    } else if da < 0.0 {
                        tv[a] = (v[a] as f32 - o.get(a)) * ia;
                        dv[a] = -ia;
                    } else {
                        tv[a] = f32::INFINITY;
                        dv[a] = f32::INFINITY;
                    }
                }
                let mut t = tcur;
                let mut ax = axis;
                let need_app = m.has_app && m.s_app_max[s] > tms;
                let need_van = m.has_van && m.s_van_min[s] <= tms;
                let ow = s * 8;
                loop {
                    let li = (((v[2] & 7) << 6) | ((v[1] & 7) << 3) | (v[0] & 7)) as usize;
                    let o2 = li + s * 512;
                    if (m.occ[ow + (li >> 6)] >> (li & 63)) & 1 != 0
                        && (!need_app || m.app[o2] <= tms)
                        && (!need_van || m.van[o2] > tms)
                    {
                        let mat = m.mats[o2];
                        let ok = match clip {
                            None => true,
                            Some((n, dd, ow, dw)) => {
                                let pw = ow + dw * t;
                                n.dot(pw) + dd >= 0.0
                            }
                        };
                        if ok {
                            return Some((t, ax as u32, step[ax] > 0, v, mat));
                        }
                    }
                    let a = argmin3(tv);
                    t = tv[a];
                    if t > texit {
                        break;
                    }
                    v[a] += step[a];
                    if v[a] < base[a] || v[a] > base[a] + 7 || v[a] < 0 || v[a] >= m.dims[a] {
                        break;
                    }
                    tv[a] += dv[a];
                    ax = a;
                }
            }
        }
        first_brick = false;
        if slot == 0 {
            let k = m.bdist[bi];
            if k >= 2 {
                // safe L-inf travel of (k-1) bricks from the current point
                let ad = d.abs();
                let dmax = ad.x.max(ad.y).max(ad.z);
                let tj = tcur + ((k - 1) as f32 * 8.0) / dmax;
                if tj >= t1 {
                    return None;
                }
                let pj = o + d * tj;
                let mut ok = true;
                for a in 0..3 {
                    let c = (pj.get(a) / 8.0).floor() as i32;
                    if c < 0 || c >= m.bd[a] {
                        ok = false;
                    }
                    b[a] = c.clamp(0, m.bd[a] - 1);
                }
                if !ok {
                    return None;
                }
                for a in 0..3 {
                    let da = d.get(a);
                    let ia = inv.get(a);
                    if da > 0.0 {
                        tnext[a] = (((b[a] + 1) * 8) as f32 - o.get(a)) * ia;
                    } else if da < 0.0 {
                        tnext[a] = ((b[a] * 8) as f32 - o.get(a)) * ia;
                    }
                }
                tcur = tj;
                continue;
            }
        }
        let a = argmin3(tnext);
        tcur = tnext[a];
        if tcur > t1 {
            return None;
        }
        b[a] += step[a];
        if b[a] < 0 || b[a] >= m.bd[a] {
            return None;
        }
        tnext[a] += tdel[a];
        axis = a;
    }
}

impl Space {
    /// closest hit; any=true -> any hit (shadow), skipping F_NOSHADOW prims
    pub fn trace(&self, models: &[Model], ray: &Ray, tmin: f32, tmax: f32, any: bool, camera: bool) -> Option<Hit> {
        let inv = safe_inv(ray.d);
        let mut best: Option<Hit> = None;
        let mut tbest = tmax;
        let mut stack = [0u32; 64];
        let mut sp = 1usize;
        stack[0] = 0;
        let nodes = &self.bvh.nodes;
        if self.prims.is_empty() {
            return None;
        }
        while sp > 0 {
            sp -= 1;
            let node = &nodes[stack[sp] as usize];
            let (tn, tf) = slab(ray.o, inv, node.lo, node.hi);
            if tn > tf || tf < tmin || tn > tbest {
                continue;
            }
            if node.count > 0 {
                for k in node.first..node.first + node.count {
                    let pi = self.bvh.idx[k as usize];
                    let pr = &self.prims[pi as usize];
                    if any && pr.flags & F_NOSHADOW != 0 {
                        continue;
                    }
                    if camera && pr.flags & F_NOCAM != 0 {
                        continue;
                    }
                    if pr.kind == 1 && (ray.tms < pr.app || ray.tms >= pr.van) {
                        continue;
                    }
                    let (lo, ld) = if !pr.moving && pr.xf0.q.w >= 0.9999999 {
                        let s = pr.xf0.s;
                        ((ray.o - pr.xf0.t).div(s), ray.d.div(s))
                    } else {
                        let xf = pr.xf_at(ray.tau);
                        (xf.to_local(ray.o), xf.dir_to_local(ray.d))
                    };
                    if pr.kind == 0 {
                        let m = &models[pr.id as usize];
                        let clip = if pr.clip[0] != 0.0 || pr.clip[1] != 0.0 || pr.clip[2] != 0.0 {
                            Some((v3(pr.clip[0], pr.clip[1], pr.clip[2]), pr.clip[3], ray.o, ray.d))
                        } else {
                            None
                        };
                        if let Some((t, axis, neg, vox, mat)) = trace_model(m, lo, ld, tmin, tbest * 1.00002 + 1e-6, ray.tms, clip) {
                            let tie = (t - tbest).abs() <= 2e-5 * tbest + 1e-6;
                            let better = if let Some(b) = &best { if tie { pi < b.prim } else { t < tbest } } else { t <= tbest };
                            if better {
                                tbest = t;
                                best = Some(Hit { t, prim: pi, axis, neg, vox, mat, lp: lo + ld * t });
                                if any {
                                    return best;
                                }
                            }
                        }
                    } else {
                        let linv = safe_inv(ld);
                        let mut tn = f32::NEG_INFINITY;
                        let mut tf = f32::INFINITY;
                        let mut ea = 0;
                        for a in 0..3 {
                            let t1 = (-0.5 - lo.get(a)) * linv.get(a);
                            let t2 = (0.5 - lo.get(a)) * linv.get(a);
                            let (l, h) = if t1 < t2 { (t1, t2) } else { (t2, t1) };
                            if l > tn {
                                tn = l;
                                ea = a;
                            }
                            tf = tf.min(h);
                        }
                        let clip_ok = if pr.clip[0] != 0.0 || pr.clip[1] != 0.0 || pr.clip[2] != 0.0 {
                            let pw = ray.o + ray.d * tn;
                            pr.clip[0] * pw.x + pr.clip[1] * pw.y + pr.clip[2] * pw.z + pr.clip[3] >= 0.0
                        } else {
                            true
                        };
                        if clip_ok && tn <= tf && tn >= tmin && tn < tbest {
                            tbest = tn;
                            best = Some(Hit {
                                t: tn,
                                prim: pi,
                                axis: ea as u32,
                                neg: ld.get(ea) > 0.0,
                                vox: [0, 0, 0],
                                mat: pr.id as u16,
                                lp: lo + ld * tn,
                            });
                            if any {
                                return best;
                            }
                        }
                    }
                }
            } else {
                let l = node.first;
                let r = l + 1;
                let nl = &nodes[l as usize];
                let nr = &nodes[r as usize];
                let (ln, lf) = slab(ray.o, inv, nl.lo, nl.hi);
                let (rn, rf) = slab(ray.o, inv, nr.lo, nr.hi);
                let lhit = ln <= lf && lf >= tmin && ln <= tbest;
                let rhit = rn <= rf && rf >= tmin && rn <= tbest;
                if lhit && rhit {
                    if ln < rn {
                        stack[sp] = r;
                        stack[sp + 1] = l;
                    } else {
                        stack[sp] = l;
                        stack[sp + 1] = r;
                    }
                    sp += 2;
                } else if lhit {
                    stack[sp] = l;
                    sp += 1;
                } else if rhit {
                    stack[sp] = r;
                    sp += 1;
                }
                if sp >= 62 {
                    sp = 62;
                }
            }
        }
        best
    }
}
