// Path-tracing integrator for the voxel scene.
#![allow(dead_code)]
use crate::math::*;
use crate::scene::*;
use std::f32::consts::PI;

pub struct Settings {
    pub window: Option<[f32; 12]>, // eye(3), centre(3), half-u(3), half-v(3): off-axis window camera
    pub w: usize,
    pub h: usize,
    pub spp: usize,
    pub max_diffuse: u32,
    pub max_spec: u32,
    pub frame_seed: u32,
    pub clamp_indirect: f32,
}

pub struct Ctx<'a> {
    pub models: &'a [Model],
    pub mats: &'a [Mat],
    pub fr: &'a Frame,
    pub st: &'a Settings,
}

#[inline(always)]
fn axis_vec(axis: u32, neg: bool) -> V3 {
    let s = if neg { -1.0 } else { 1.0 };
    match axis {
        0 => v3(s, 0.0, 0.0),
        1 => v3(0.0, s, 0.0),
        _ => v3(0.0, 0.0, s),
    }
}

// ----------------------------------------------------------------- sky
fn vnoise2(x: f32, y: f32) -> f32 {
    let xi = x.floor();
    let yi = y.floor();
    let fx = x - xi;
    let fy = y - yi;
    let h = |a: f32, b: f32| (hash3(a as i32, b as i32, 7, 1234) >> 8) as f32 * (1.0 / 16777216.0);
    let ux = fx * fx * (3.0 - 2.0 * fx);
    let uy = fy * fy * (3.0 - 2.0 * fy);
    let a = h(xi, yi);
    let b = h(xi + 1.0, yi);
    let c = h(xi, yi + 1.0);
    let d = h(xi + 1.0, yi + 1.0);
    a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy
}

fn fbm2(mut x: f32, mut y: f32, oct: u32) -> f32 {
    let mut s = 0.0;
    let mut a = 0.5;
    for _ in 0..oct {
        s += a * vnoise2(x, y);
        let nx = 1.6 * x - 1.2 * y + 17.3;
        let ny = 1.2 * x + 1.6 * y - 9.1;
        x = nx;
        y = ny;
        a *= 0.5;
    }
    s
}

pub const LUT_W: usize = 256;
pub const LUT_H: usize = 128;

pub fn build_skylut(e: &Env) -> Vec<V3> {
    let mut out = vec![V3::ZERO; LUT_W * LUT_H];
    for j in 0..LUT_H {
        let th = (j as f32 + 0.5) / LUT_H as f32 * PI; // 0 = up
        for i in 0..LUT_W {
            let ph = (i as f32 + 0.5) / LUT_W as f32 * 2.0 * PI;
            let d = v3(th.sin() * ph.cos(), th.cos(), th.sin() * ph.sin());
            out[j * LUT_W + i] = sky(e, d, false);
        }
    }
    out
}

#[inline(always)]
pub fn sky_lut(lut: &[V3], d: V3) -> V3 {
    let th = d.y.clamp(-1.0, 1.0).acos() / PI * LUT_H as f32 - 0.5;
    let mut ph = d.z.atan2(d.x);
    if ph < 0.0 {
        ph += 2.0 * PI;
    }
    let ph = ph / (2.0 * PI) * LUT_W as f32 - 0.5;
    let j0 = th.floor();
    let fj = th - j0;
    let i0 = ph.floor();
    let fi = ph - i0;
    let j0i = (j0 as i32).clamp(0, LUT_H as i32 - 1) as usize;
    let j1i = (j0 as i32 + 1).clamp(0, LUT_H as i32 - 1) as usize;
    let i0i = ((i0 as i32).rem_euclid(LUT_W as i32)) as usize;
    let i1i = ((i0 as i32 + 1).rem_euclid(LUT_W as i32)) as usize;
    let a = lut[j0i * LUT_W + i0i];
    let b = lut[j0i * LUT_W + i1i];
    let c = lut[j1i * LUT_W + i0i];
    let dd = lut[j1i * LUT_W + i1i];
    (a * (1.0 - fi) + b * fi) * (1.0 - fj) + (c * (1.0 - fi) + dd * fi) * fj
}

pub fn sky(e: &Env, d: V3, with_sun: bool) -> V3 {
    let h = d.y;
    let mut col;
    if h >= 0.0 {
        let t = smoothstep(0.0, 1.0, h.powf(0.55));
        col = e.horizon.lerp(e.zenith, t);
    } else {
        let t = smoothstep(0.0, 0.35, -h);
        col = e.horizon.lerp(e.ground, t);
    }
    let c = d.dot(e.sun_dir).max(0.0);
    let hz = 1.0 - h.abs().min(1.0);
    let glow = e.glow * (0.35 * c.powf(6.0) * (0.4 + 0.6 * hz) + 1.2 * c.powf(48.0) + 4.0 * c.powf(700.0));
    col += glow;
    // high procedural clouds: cloud[0]=coverage, [1]=scale, [2]=brightness, [3]=altitude
    if with_sun && e.cloud[0] > 0.0 && h > 0.015 {
        let k = e.cloud[3] / h;
        let px = d.x * k * e.cloud[1];
        let pz = d.z * k * e.cloud[1];
        let n = fbm2(px, pz, 5);
        let cov = smoothstep(1.0 - e.cloud[0], 1.0 - e.cloud[0] + 0.28, n);
        let fade = smoothstep(0.015, 0.12, h);
        let lit = e.horizon * 1.05 + e.glow * (0.6 * c.powf(4.0) + 0.25) ;
        let ccol = lit * e.cloud[2];
        col = col.lerp(ccol, cov * fade * 0.85);
    }
    if with_sun {
        let ca = e.sun_ang.max(0.004);
        let cosd = ca.cos();
        let cc = d.dot(e.sun_dir);
        if cc > cosd {
            let r = ((1.0 - cc) / (1.0 - cosd)).clamp(0.0, 1.0);
            let limb = 1.0 - 0.45 * r;
            let rad = e.sun_rgb * (1.0 / (PI * ca * ca)) * 0.35 * limb;
            col += rad;
        }
    }
    col * e.sky_scale.max(1e-6)
}

// ----------------------------------------------------------------- shading helpers
pub struct SurfInfo {
    pub p: V3,
    pub ng: V3,
    pub ns: V3,
    pub albedo: V3,
    pub mat: Mat,
}

/// world-space position, normals (with bevel) and albedo of a hit
pub fn surf(ctx: &Ctx, space: &Space, ray: &Ray, h: &Hit) -> SurfInfo {
    let pr = &space.prims[h.prim as usize];
    let xf = pr.xf_at(ray.tau);
    let nl = axis_vec(h.axis, h.neg);
    let ng = xf.normal_to_world(nl);
    let p = ray.o + ray.d * h.t;
    let mat = ctx.mats[h.mat as usize];
    let mut albedo = mat.albedo;
    let mut nsl = nl;
    let bev = if pr.flags & F_NOBEVEL != 0 { 0.0 } else { mat.bevel };
    if pr.kind == 0 {
        let m = &ctx.models[pr.id as usize];
        let v = h.vox;
        if mat.jitter > 0.0 {
            let hh = hash3(v[0] + m.org[0], v[1] + m.org[1], v[2] + m.org[2], if m.org == [0, 0, 0] { pr.id.wrapping_mul(31) + 7 } else { 7 });
            let j = ((hh >> 8) as f32 * (1.0 / 16777216.0)) * 2.0 - 1.0;
            albedo = albedo * (1.0 + mat.jitter * j);
        }
        if bev > 0.0 {
            let a = h.axis as usize;
            let s = if h.neg { -1 } else { 1 };
            let mut out = [v[0], v[1], v[2]];
            out[a] += s; // voxel in front of the face
            for b in 0..3 {
                if b == a {
                    continue;
                }
                let f = h.lp.get(b) - v[b] as f32;
                for (side, dist) in [(-1i32, f), (1i32, 1.0 - f)] {
                    if dist < bev {
                        let mut nb = [v[0], v[1], v[2]];
                        nb[b] += side;
                        let mut nb2 = out;
                        nb2[b] += side;
                        if m.get(nb[0], nb[1], nb[2], ray.tms) == 0 && m.get(nb2[0], nb2[1], nb2[2], ray.tms) == 0 {
                            let k = 1.0 - dist / bev;
                            let k = k * k * 0.9;
                            let mut e = V3::ZERO;
                            e.set(b, side as f32);
                            nsl = nsl + e * k;
                        }
                    }
                }
            }
        }
    } else {
        // box: per-box jitter from its position; bevel on all edges in physical units
        if mat.jitter > 0.0 {
            let c = pr.xf0.t * 37.0;
            let hh = hash3(c.x as i32, c.y as i32, c.z as i32, 99);
            let j = ((hh >> 8) as f32 * (1.0 / 16777216.0)) * 2.0 - 1.0;
            albedo = albedo * (1.0 + mat.jitter * j);
        }
        if bev > 0.0 {
            let a = h.axis as usize;
            let size = xf.s;
            let smin = size.x.min(size.y).min(size.z);
            for b in 0..3 {
                if b == a {
                    continue;
                }
                let wb = bev * smin / size.get(b); // bevel width in local units
                let f = h.lp.get(b) + 0.5;
                for (side, dist) in [(-1.0f32, f), (1.0f32, 1.0 - f)] {
                    if dist < wb {
                        let k = 1.0 - dist / wb;
                        let k = k * k * 0.9;
                        let mut e = V3::ZERO;
                        e.set(b, side);
                        nsl = nsl + e * k;
                    }
                }
            }
        }
    }
    let ns = if nsl != nl { xf.normal_to_world(nsl.norm()) } else { ng };
    SurfInfo { p, ng, ns, albedo: albedo.min(V3::ONE), mat }
}

#[inline(always)]
fn reflect(d: V3, n: V3) -> V3 {
    d - n * (2.0 * d.dot(n))
}

#[inline(always)]
fn fresnel(cos: f32, f0: f32) -> f32 {
    let m = (1.0 - cos).clamp(0.0, 1.0);
    let m2 = m * m;
    f0 + (1.0 - f0) * m2 * m2 * m
}

#[inline(always)]
fn quad_hit(c: V3, u: V3, v: V3, n: V3, o: V3, d: V3, tmax: f32) -> Option<f32> {
    let dn = d.dot(n);
    let t = (c - o).dot(n) / dn;
    if !(t > 1e-5 && t < tmax) {
        return None;
    }
    let x = o + d * t - c;
    let su = x.dot(u) / u.dot(u);
    let sv = x.dot(v) / v.dot(v);
    if su.abs() <= 1.0 && sv.abs() <= 1.0 {
        Some(t)
    } else {
        None
    }
}

/// portal crossing test; island (0): ray must enter the A-quad front (d.n < 0); world (1): ray must cross a
/// B-quad from behind (d.n > 0). Returns (t, which-B-quad).
#[inline(always)]
fn portal_hit(p: &Portal, sidx: u32, o: V3, d: V3, tmax: f32) -> Option<(f32, u32)> {
    if !p.enabled {
        return None;
    }
    let dn = d.dot(p.n);
    if sidx == 0 {
        if dn >= 0.0 {
            return None;
        }
        return quad_hit(p.c, p.u, p.v, p.n, o, d, tmax).map(|t| (t, 0));
    }
    if dn <= 0.0 {
        return None;
    }
    let mut best: Option<(f32, u32)> = None;
    if let Some(t) = quad_hit(p.c + p.t, p.u, p.v, p.n, o, d, tmax) {
        best = Some((t, 0));
    }
    if p.has2 {
        let tm = best.map(|b| b.0).unwrap_or(tmax);
        if let Some(t) = quad_hit(p.c + p.t2, p.u, p.v, p.n, o, d, tm) {
            best = Some((t, 1));
        }
    }
    best
}

pub fn portal_hit_pub(p: &Portal, sidx: u32, o: V3, d: V3, tmax: f32) -> Option<(f32, u32)> {
    portal_hit(p, sidx, o, d, tmax)
}

/// translation-only portals (q is identity in this film)
#[inline(always)]
pub fn portal_map(p: &Portal, from: u32, which: u32, x: V3, d: V3) -> (V3, V3) {
    if from == 0 {
        (x + p.t, d)
    } else if which == 0 {
        (x - p.t, d)
    } else {
        (x - p.t2, d)
    }
}

pub struct Sampler {
    pub s: u32,
    pub offs: [(f32, f32); 6],
    pub dim: usize,
    pub rng: Rng,
}

impl Sampler {
    pub fn new(px: usize, py: usize, s: usize, seed: u32) -> Sampler {
        let mut offs = [(0f32, 0f32); 6];
        let mut h = hash3(px as i32, py as i32, 12345, seed);
        for o in offs.iter_mut() {
            h = hash_u32(h ^ 0x68e31da4);
            let a = (h >> 8) as f32 / 16777216.0;
            h = hash_u32(h ^ 0xb5297a4d);
            let b = (h >> 8) as f32 / 16777216.0;
            *o = (a, b);
        }
        let rng = Rng::new(((hash3(px as i32, py as i32, s as i32, 31337 ^ seed) as u64) << 1) | 1);
        Sampler { s: s as u32, offs, dim: 0, rng }
    }
    #[inline(always)]
    pub fn next2(&mut self) -> (f32, f32) {
        if self.dim < 6 {
            let r = r2(self.s, self.offs[self.dim]);
            self.dim += 1;
            r
        } else {
            (self.rng.f(), self.rng.f())
        }
    }
    #[inline(always)]
    pub fn f(&mut self) -> f32 {
        self.rng.f()
    }
}

pub struct Sample {
    pub col: V3,
    pub alb: V3,
    pub nrm: V3,
}

/// camera samples whose first segment crossed a portal before hitting a surface (per-frame statistic)
pub static PORTAL_FIRST_HITS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// aerial perspective of one space's haze over `dist` (density taken at height `hy`), applied in camera order
#[inline(always)]
fn aerial(env: &Env, d: V3, hy: f32, dist: f32, l: &mut V3, thr: &mut V3) {
    if env.haze_dens <= 0.0 || dist <= 0.0 {
        return;
    }
    let hgt = (hy - env.haze_h0).max(0.0);
    let dens = env.haze_dens * (-env.haze_falloff * hgt).exp();
    let tr = (-dens * dist).exp();
    let c = d.dot(env.sun_dir).max(0.0);
    let ins = env.haze + env.glow * (0.25 * c.powf(8.0));
    *l += thr.mul(ins) * (1.0 - tr);
    *thr = *thr * tr;
}

/// Trace one camera path.
pub fn trace_path(ctx: &Ctx, mut sidx: u32, mut ray: Ray, rng: &mut Sampler) -> Sample {
    let fr = ctx.fr;
    let mut l = V3::ZERO;
    let mut thr = V3::ONE;
    let mut alb = V3::ZERO;
    let mut nrm = V3::ZERO;
    let mut specular = true;
    let mut ndiff = 0u32;
    let mut nspec = 0u32;
    let mut first = true;
    let mut portal_hops = 0;
    // pieces of the first (camera) segment travelled before a portal: (space, length, height at the crossing).
    // Aerial perspective is integrated per space, so a surface right behind a portal gets the same haze as the
    // same surface seen directly from the camera's space (no step when content switches spaces).
    let mut pre: [(u32, f32, f32); 3] = [(0, 0.0, 0.0); 3];
    let mut npre = 0usize;
    loop {
        let space = &fr.spaces[sidx as usize];
        let hit = space.trace(ctx.models, &ray, 1e-4, 1e7, false, first);
        let thit = hit.map(|h| h.t).unwrap_or(1e7);
        if specular && portal_hops < 3 {
            if let Some((tp, wq)) = portal_hit(&fr.portal, sidx, ray.o, ray.d, thit) {
                let (o2, d2) = portal_map(&fr.portal, sidx, wq, ray.o + ray.d * tp, ray.d);
                if first && npre < 3 {
                    pre[npre] = (sidx, tp, (ray.o + ray.d * tp).y);
                    npre += 1;
                }
                ray.o = o2;
                ray.d = d2.norm();
                sidx = 1 - sidx;
                portal_hops += 1;
                continue;
            }
        }
        let env = &space.env;
        match hit {
            None => {
                let s = if specular || space.skylut.is_empty() { sky(env, ray.d, specular) } else { sky_lut(&space.skylut, ray.d) };
                l += thr.mul(s);
                if first {
                    alb = (s * 0.5).min(V3::ONE);
                    nrm = V3::ZERO;
                }
                break;
            }
            Some(h) => {
                let si = surf(ctx, space, &ray, &h);
                let mut ns = si.ns;
                let mut ng = si.ng;
                if ng.dot(ray.d) > 0.0 {
                    ng = -ng;
                }
                if ns.dot(ray.d) > 0.0 {
                    ns = ns - ray.d * (1.01 * ns.dot(ray.d));
                    ns = ns.norm();
                }
                if first {
                    alb = if si.mat.kind == 1 { (si.mat.emit).min(V3::ONE) } else { si.albedo };
                    nrm = ns;
                    // aerial perspective on the first segment: camera-side pieces first, then the hit space
                    if npre > 0 {
                        PORTAL_FIRST_HITS.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
                    }
                    for k in 0..npre {
                        let (ps, plen, phy) = pre[k];
                        aerial(&fr.spaces[ps as usize].env, ray.d, phy, plen, &mut l, &mut thr);
                    }
                    aerial(env, ray.d, si.p.y, h.t, &mut l, &mut thr);
                }
                first = false;
                let mat = si.mat;
                // emission
                if mat.kind == 1 {
                    let e = mat.emit;
                    if specular {
                        l += thr.mul(e);
                    } else {
                        let c = thr.mul(e);
                        let m = c.maxc();
                        l += if m > ctx.st.clamp_indirect { c * (ctx.st.clamp_indirect / m) } else { c };
                    }
                    break;
                }
                let p = si.p + ng * 2e-4;
                // choose lobe
                let cosv = (-ray.d).dot(ns).max(0.0);
                let mut spec_prob = 0.0;
                let mut f0 = 0.04;
                match mat.kind {
                    2 => spec_prob = 1.0,
                    3 => {
                        f0 = 0.04 + mat.spec;
                        spec_prob = fresnel(cosv, f0).max(0.08);
                    }
                    4 => {
                        f0 = 0.02;
                        spec_prob = 1.0;
                    }
                    _ => {}
                }
                let do_spec = spec_prob > 0.0 && rng.f() < spec_prob;
                if do_spec {
                    if nspec >= ctx.st.max_spec {
                        break;
                    }
                    nspec += 1;
                    let mut n2 = ns;
                    if mat.kind == 4 {
                        // water: animated small waves (normal perturbation)
                        let t = fr.time;
                        let x = si.p.x;
                        let z = si.p.z;
                        let dx = 0.035 * (x * 3.1 + t * 1.3).cos() + 0.025 * (x * 7.3 - z * 2.1 + t * 2.1).cos()
                            + 0.015 * ((x + z) * 13.0 + t * 3.0).cos();
                        let dz = 0.035 * (z * 2.7 - t * 1.1).cos() + 0.025 * (z * 6.1 + x * 1.7 - t * 1.7).cos()
                            + 0.015 * ((z - x) * 11.0 - t * 2.6).cos();
                        n2 = (ns + v3(dx, 0.0, dz)).norm();
                    }
                    let mut r = reflect(ray.d, n2);
                    if mat.rough > 0.001 && mat.kind != 4 {
                        r = cone_dir(r, mat.rough * 0.8, rng.f(), rng.f());
                    }
                    if r.dot(ng) <= 0.0 {
                        r = reflect(ray.d, ng);
                    }
                    let w = match mat.kind {
                        2 => si.albedo,
                        4 => {
                            // water: reflection weighted by Fresnel, plus body color (absorbed/scattered)
                            let fr_ = fresnel((-ray.d).dot(n2).max(0.0), f0);
                            let body = si.albedo * 0.35;
                            let skyamb = if space.skylut.is_empty() { sky(env, v3(0.0, 1.0, 0.0), false) } else { space.skylut[LUT_W / 2] };
                            l += thr.mul(body.mul(skyamb)) * (1.0 - fr_);
                            V3::splat(fr_)
                        }
                        _ => V3::splat(fresnel(cosv, f0) / spec_prob),
                    };
                    thr = thr.mul(w);
                    ray = Ray { o: p, d: r, tau: ray.tau, tms: ray.tms };
                    specular = true;
                    if thr.maxc() < 1e-4 {
                        break;
                    }
                    continue;
                }
                // diffuse lobe weight compensation for gloss
                let mut alb_d = si.albedo;
                if mat.kind == 3 {
                    alb_d = alb_d * ((1.0 - fresnel(cosv, f0)) / (1.0 - spec_prob)).min(1.5);
                }
                // --- direct sun
                let sd = env.sun_dir;
                let cs = ns.dot(sd);
                if env.sun_rgb.maxc() > 0.0 && cs > 0.0 && sd.dot(ng) > -0.05 {
                    let (u1, u2) = rng.next2();
                    let dir = cone_dir(sd, env.sun_ang, u1, u2);
                    if dir.dot(ng) > 0.0 {
                        let sr = Ray { o: p, d: dir, tau: ray.tau, tms: ray.tms };
                        if space.trace(ctx.models, &sr, 1e-4, 1e7, true, false).is_none() {
                            l += thr.mul(alb_d).mul(env.sun_rgb) * (cs / PI);
                        }
                    }
                }
                // --- point lights (importance pick one)
                let nl_ = space.lights.len();
                if nl_ > 0 {
                    let mut wsum = 0.0;
                    let mut ws = [0f32; 64];
                    let n = nl_.min(64);
                    for i in 0..n {
                        let li = &space.lights[i];
                        let dd = li.pos - si.p;
                        let d2 = dd.dot(dd).max(1e-4);
                        let w = li.rgb.maxc() / d2 * (ns.dot(dd) / d2.sqrt()).max(0.02);
                        ws[i] = w;
                        wsum += w;
                    }
                    if wsum > 0.0 {
                        let mut u = rng.f() * wsum;
                        let mut k = 0;
                        while k < n - 1 && u > ws[k] {
                            u -= ws[k];
                            k += 1;
                        }
                        let li = &space.lights[k];
                        let pdf = ws[k] / wsum;
                        // sample point on light sphere
                        let (u1, u2) = rng.next2();
                        let rd = cos_hemi((si.p - li.pos).norm(), u1, u2);
                        let lp = li.pos + rd * li.radius;
                        let dd = lp - p;
                        let dist = dd.len();
                        let dir = dd / dist;
                        let c = ns.dot(dir);
                        if c > 0.0 {
                            let sr = Ray { o: p, d: dir, tau: ray.tau, tms: ray.tms };
                            if space.trace(ctx.models, &sr, 1e-4, dist - li.radius * 1.05, true, false).is_none() {
                                let e = li.rgb * (c / (dist * dist).max(li.radius * li.radius));
                                l += thr.mul(alb_d).mul(e) * (1.0 / (PI * pdf));
                            }
                        }
                    }
                }
                // --- indirect
                if ndiff >= ctx.st.max_diffuse {
                    break;
                }
                ndiff += 1;
                let (u1, u2) = rng.next2();
                let nd = cos_hemi(ns, u1, u2);
                let nd = if nd.dot(ng) <= 0.0 { cos_hemi(ng, rng.f(), rng.f()) } else { nd };
                thr = thr.mul(alb_d);
                if ndiff >= 2 {
                    let pcont = thr.maxc().min(0.95);
                    if rng.f() > pcont {
                        break;
                    }
                    thr = thr * (1.0 / pcont);
                }
                ray = Ray { o: p, d: nd, tau: ray.tau, tms: ray.tms };
                specular = false;
            }
        }
    }
    if !(l.x.is_finite() && l.y.is_finite() && l.z.is_finite()) {
        l = V3::ZERO;
    }
    Sample { col: l, alb, nrm }
}

/// R2 low-discrepancy sequence
#[inline(always)]
pub fn r2(i: u32, off: (f32, f32)) -> (f32, f32) {
    let a1 = 0.754_877_7_f32;
    let a2 = 0.569_840_3_f32;
    let x = (off.0 + a1 * i as f32).fract();
    let y = (off.1 + a2 * i as f32).fract();
    (x, y)
}

pub fn camera_ray(ctx: &Ctx, px: usize, py: usize, s: usize, rng: &mut Rng) -> (u32, Ray) {
    let fr = ctx.fr;
    let st = ctx.st;
    let hp = hash3(px as i32, py as i32, 0, 777 ^ st.frame_seed);
    let off = ((hp >> 8) as f32 / 16777216.0, (hash_u32(hp) >> 8) as f32 / 16777216.0);
    let (jx, jy) = r2(s as u32, off);
    let hp2 = hash_u32(hp ^ 0x9e37);
    let off2 = ((hp2 >> 8) as f32 / 16777216.0, (hash_u32(hp2) >> 8) as f32 / 16777216.0);
    let (lu, lv) = r2(s as u32 * 7 + 3, off2);
    let tau = ((s as f32 + ((hash_u32(hp2 ^ 0x51) >> 8) as f32 / 16777216.0)) / st.spp as f32).fract();
    let _ = rng;
    let cam = &fr.cam;
    let pos = cam.p0.lerp(cam.p1, tau);
    let q = cam.q0.nlerp(cam.q1, tau);
    let aspect = st.w as f32 / st.h as f32;
    let th = (cam.fovy.to_radians() * 0.5).tan();
    let sx = ((px as f32 + jx) / st.w as f32 * 2.0 - 1.0) * th * aspect;
    let sy = (1.0 - (py as f32 + jy) / st.h as f32 * 2.0) * th;
    let dcam = v3(sx, sy, -1.0);
    let mut o = pos;
    let mut d = q.rot(dcam).norm();
    if let Some(wv) = st.window {
        let eye = v3(wv[0], wv[1], wv[2]);
        let c = v3(wv[3], wv[4], wv[5]);
        let u = v3(wv[6], wv[7], wv[8]);
        let v = v3(wv[9], wv[10], wv[11]);
        let fx = (px as f32 + jx) / st.w as f32 * 2.0 - 1.0;
        let fy = 1.0 - (py as f32 + jy) / st.h as f32 * 2.0;
        let pt = c + u * fx + v * fy;
        o = pt;
        d = (pt - eye).norm();
        let tsec = fr.time;
        let tms = (tsec * 1000.0).round().clamp(0.0, 65534.0) as u16;
        return (cam.space, Ray { o, d, tau, tms });
    }
    if cam.aperture > 0.0 {
        let focus_p = pos + q.rot(dcam) * cam.focus; // focal plane at distance `focus` along -z
        let r = lu.sqrt() * cam.aperture;
        let phi = 2.0 * PI * lv;
        let lens = q.rot(v3(r * phi.cos(), r * phi.sin(), 0.0));
        o = pos + lens;
        d = (focus_p - o).norm();
    }
    let tsec = fr.time + (tau - 0.5) * fr.shutter;
    let tms = (tsec * 1000.0).round().clamp(0.0, 65534.0) as u16;
    // camera origin crossing the portal during the shutter (anchor = shutter-open position)
    let mut sidx = cam.space;
    let anchor = cam.p0;
    let seg = o - anchor;
    let sl = seg.len();
    if sl > 1e-6 {
        if let Some((_tp, wq)) = portal_hit(&fr.portal, sidx, anchor, seg / sl, sl) {
            let (o2, d2) = portal_map(&fr.portal, sidx, wq, o, d);
            o = o2;
            d = d2;
            sidx = 1 - sidx;
        }
    }
    (sidx, Ray { o, d, tau, tms })
}
