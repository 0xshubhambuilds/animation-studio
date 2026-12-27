// Small vector / quaternion math for the voxel path tracer.
#![allow(dead_code)]
use std::ops::{Add, AddAssign, Div, Mul, MulAssign, Neg, Sub};

#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct V3 {
    pub x: f32,
    pub y: f32,
    pub z: f32,
}

#[inline(always)]
pub const fn v3(x: f32, y: f32, z: f32) -> V3 {
    V3 { x, y, z }
}

impl V3 {
    pub const ZERO: V3 = v3(0.0, 0.0, 0.0);
    pub const ONE: V3 = v3(1.0, 1.0, 1.0);
    #[inline(always)]
    pub fn splat(a: f32) -> V3 {
        v3(a, a, a)
    }
    #[inline(always)]
    pub fn dot(self, o: V3) -> f32 {
        self.x * o.x + self.y * o.y + self.z * o.z
    }
    #[inline(always)]
    pub fn cross(self, o: V3) -> V3 {
        v3(
            self.y * o.z - self.z * o.y,
            self.z * o.x - self.x * o.z,
            self.x * o.y - self.y * o.x,
        )
    }
    #[inline(always)]
    pub fn len(self) -> f32 {
        self.dot(self).sqrt()
    }
    #[inline(always)]
    pub fn norm(self) -> V3 {
        let l = self.len();
        if l > 0.0 {
            self * (1.0 / l)
        } else {
            self
        }
    }
    #[inline(always)]
    pub fn mul(self, o: V3) -> V3 {
        v3(self.x * o.x, self.y * o.y, self.z * o.z)
    }
    #[inline(always)]
    pub fn div(self, o: V3) -> V3 {
        v3(self.x / o.x, self.y / o.y, self.z / o.z)
    }
    #[inline(always)]
    pub fn min(self, o: V3) -> V3 {
        v3(self.x.min(o.x), self.y.min(o.y), self.z.min(o.z))
    }
    #[inline(always)]
    pub fn max(self, o: V3) -> V3 {
        v3(self.x.max(o.x), self.y.max(o.y), self.z.max(o.z))
    }
    #[inline(always)]
    pub fn get(self, i: usize) -> f32 {
        match i {
            0 => self.x,
            1 => self.y,
            _ => self.z,
        }
    }
    #[inline(always)]
    pub fn set(&mut self, i: usize, v: f32) {
        match i {
            0 => self.x = v,
            1 => self.y = v,
            _ => self.z = v,
        }
    }
    #[inline(always)]
    pub fn lerp(self, o: V3, t: f32) -> V3 {
        self + (o - self) * t
    }
    #[inline(always)]
    pub fn maxc(self) -> f32 {
        self.x.max(self.y).max(self.z)
    }
    #[inline(always)]
    pub fn luma(self) -> f32 {
        0.2126 * self.x + 0.7152 * self.y + 0.0722 * self.z
    }
    #[inline(always)]
    pub fn abs(self) -> V3 {
        v3(self.x.abs(), self.y.abs(), self.z.abs())
    }
    #[inline(always)]
    pub fn exp(self) -> V3 {
        v3(self.x.exp(), self.y.exp(), self.z.exp())
    }
}

impl Add for V3 {
    type Output = V3;
    #[inline(always)]
    fn add(self, o: V3) -> V3 {
        v3(self.x + o.x, self.y + o.y, self.z + o.z)
    }
}
impl AddAssign for V3 {
    #[inline(always)]
    fn add_assign(&mut self, o: V3) {
        self.x += o.x;
        self.y += o.y;
        self.z += o.z;
    }
}
impl Sub for V3 {
    type Output = V3;
    #[inline(always)]
    fn sub(self, o: V3) -> V3 {
        v3(self.x - o.x, self.y - o.y, self.z - o.z)
    }
}
impl Mul<f32> for V3 {
    type Output = V3;
    #[inline(always)]
    fn mul(self, s: f32) -> V3 {
        v3(self.x * s, self.y * s, self.z * s)
    }
}
impl MulAssign<f32> for V3 {
    #[inline(always)]
    fn mul_assign(&mut self, s: f32) {
        self.x *= s;
        self.y *= s;
        self.z *= s;
    }
}
impl Div<f32> for V3 {
    type Output = V3;
    #[inline(always)]
    fn div(self, s: f32) -> V3 {
        self * (1.0 / s)
    }
}
impl Neg for V3 {
    type Output = V3;
    #[inline(always)]
    fn neg(self) -> V3 {
        v3(-self.x, -self.y, -self.z)
    }
}

/// Unit quaternion (x, y, z, w).
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Quat {
    pub x: f32,
    pub y: f32,
    pub z: f32,
    pub w: f32,
}

impl Quat {
    pub const ID: Quat = Quat { x: 0.0, y: 0.0, z: 0.0, w: 1.0 };
    #[inline(always)]
    pub fn rot(self, v: V3) -> V3 {
        let q = v3(self.x, self.y, self.z);
        let t = q.cross(v) * 2.0;
        v + t * self.w + q.cross(t)
    }
    #[inline(always)]
    pub fn inv_rot(self, v: V3) -> V3 {
        let q = v3(-self.x, -self.y, -self.z);
        let t = q.cross(v) * 2.0;
        v + t * self.w + q.cross(t)
    }
    #[inline(always)]
    pub fn nlerp(self, o: Quat, t: f32) -> Quat {
        let d = self.x * o.x + self.y * o.y + self.z * o.z + self.w * o.w;
        let s = if d < 0.0 { -1.0 } else { 1.0 };
        let a = 1.0 - t;
        let b = t * s;
        let q = Quat {
            x: self.x * a + o.x * b,
            y: self.y * a + o.y * b,
            z: self.z * a + o.z * b,
            w: self.w * a + o.w * b,
        };
        let l = (q.x * q.x + q.y * q.y + q.z * q.z + q.w * q.w).sqrt();
        Quat { x: q.x / l, y: q.y / l, z: q.z / l, w: q.w / l }
    }
    /// Spherical interpolation (used for large per-shutter rotations such as wheels).
    pub fn slerp(self, o: Quat, t: f32) -> Quat {
        let mut d = self.x * o.x + self.y * o.y + self.z * o.z + self.w * o.w;
        let mut o2 = o;
        if d < 0.0 {
            d = -d;
            o2 = Quat { x: -o.x, y: -o.y, z: -o.z, w: -o.w };
        }
        if d > 0.9995 {
            return self.nlerp(o2, t);
        }
        let th = d.clamp(-1.0, 1.0).acos();
        let s = th.sin();
        let a = ((1.0 - t) * th).sin() / s;
        let b = (t * th).sin() / s;
        Quat {
            x: self.x * a + o2.x * b,
            y: self.y * a + o2.y * b,
            z: self.z * a + o2.z * b,
            w: self.w * a + o2.w * b,
        }
    }
}

/// local -> world: p_w = t + R (s * p_l)
#[derive(Clone, Copy, Debug)]
pub struct Xf {
    pub q: Quat,
    pub t: V3,
    pub s: V3,
}

impl Xf {
    #[inline(always)]
    pub fn to_world(&self, p: V3) -> V3 {
        self.t + self.q.rot(p.mul(self.s))
    }
    #[inline(always)]
    pub fn dir_to_world(&self, d: V3) -> V3 {
        self.q.rot(d.mul(self.s))
    }
    #[inline(always)]
    pub fn to_local(&self, p: V3) -> V3 {
        self.q.inv_rot(p - self.t).div(self.s)
    }
    #[inline(always)]
    pub fn dir_to_local(&self, d: V3) -> V3 {
        self.q.inv_rot(d).div(self.s)
    }
    /// normal: local -> world (for axis normals with non-uniform scale use inverse transpose)
    #[inline(always)]
    pub fn normal_to_world(&self, n: V3) -> V3 {
        self.q.rot(n.div(self.s)).norm()
    }
    pub fn lerp(&self, o: &Xf, t: f32, slerp: bool) -> Xf {
        Xf {
            q: if slerp { self.q.slerp(o.q, t) } else { self.q.nlerp(o.q, t) },
            t: self.t.lerp(o.t, t),
            s: self.s.lerp(o.s, t),
        }
    }
}

#[derive(Clone, Copy, Debug)]
pub struct Aabb {
    pub lo: V3,
    pub hi: V3,
}

impl Aabb {
    pub const EMPTY: Aabb = Aabb {
        lo: v3(f32::INFINITY, f32::INFINITY, f32::INFINITY),
        hi: v3(f32::NEG_INFINITY, f32::NEG_INFINITY, f32::NEG_INFINITY),
    };
    #[inline(always)]
    pub fn grow(&mut self, p: V3) {
        self.lo = self.lo.min(p);
        self.hi = self.hi.max(p);
    }
    #[inline(always)]
    pub fn union(&self, o: &Aabb) -> Aabb {
        Aabb { lo: self.lo.min(o.lo), hi: self.hi.max(o.hi) }
    }
    #[inline(always)]
    pub fn center(&self) -> V3 {
        (self.lo + self.hi) * 0.5
    }
    #[inline(always)]
    pub fn area(&self) -> f32 {
        let d = self.hi - self.lo;
        if d.x < 0.0 {
            return 0.0;
        }
        2.0 * (d.x * d.y + d.y * d.z + d.z * d.x)
    }
}

/// slab test; returns (tnear, tfar)
#[inline(always)]
pub fn slab(o: V3, inv: V3, lo: V3, hi: V3) -> (f32, f32) {
    let t1x = (lo.x - o.x) * inv.x;
    let t2x = (hi.x - o.x) * inv.x;
    let t1y = (lo.y - o.y) * inv.y;
    let t2y = (hi.y - o.y) * inv.y;
    let t1z = (lo.z - o.z) * inv.z;
    let t2z = (hi.z - o.z) * inv.z;
    let tn = t1x.min(t2x).max(t1y.min(t2y)).max(t1z.min(t2z));
    let tf = t1x.max(t2x).min(t1y.max(t2y)).min(t1z.max(t2z));
    (tn, tf)
}

#[inline(always)]
pub fn safe_inv(d: V3) -> V3 {
    let f = |a: f32| {
        if a.abs() < 1e-12 {
            if a >= 0.0 {
                1e12
            } else {
                -1e12
            }
        } else {
            1.0 / a
        }
    };
    v3(f(d.x), f(d.y), f(d.z))
}

// ---------------- random numbers ----------------
#[inline(always)]
pub fn hash_u32(mut x: u32) -> u32 {
    x ^= x >> 16;
    x = x.wrapping_mul(0x7feb352d);
    x ^= x >> 15;
    x = x.wrapping_mul(0x846ca68b);
    x ^= x >> 16;
    x
}

#[inline(always)]
pub fn hash3(a: i32, b: i32, c: i32, seed: u32) -> u32 {
    hash_u32(
        (a as u32).wrapping_mul(0x8da6b343)
            ^ (b as u32).wrapping_mul(0xd8163841)
            ^ (c as u32).wrapping_mul(0xcb1ab31f)
            ^ seed.wrapping_mul(0x165667b1),
    )
}

pub struct Rng {
    pub s: u64,
}

impl Rng {
    pub fn new(seed: u64) -> Rng {
        let mut r = Rng { s: seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407) };
        r.next();
        r
    }
    #[inline(always)]
    pub fn next(&mut self) -> u32 {
        // PCG32
        let old = self.s;
        self.s = old.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        let xs = (((old >> 18) ^ old) >> 27) as u32;
        let rot = (old >> 59) as u32;
        xs.rotate_right(rot)
    }
    #[inline(always)]
    pub fn f(&mut self) -> f32 {
        (self.next() >> 8) as f32 * (1.0 / 16777216.0)
    }
}

#[inline(always)]
pub fn onb(n: V3) -> (V3, V3) {
    // Duff et al. branchless ONB
    let s = if n.z >= 0.0 { 1.0 } else { -1.0 };
    let a = -1.0 / (s + n.z);
    let b = n.x * n.y * a;
    (v3(1.0 + s * n.x * n.x * a, s * b, -s * n.x), v3(b, s + n.y * n.y * a, -n.y))
}

#[inline(always)]
pub fn cos_hemi(n: V3, u1: f32, u2: f32) -> V3 {
    let r = u1.sqrt();
    let phi = 2.0 * std::f32::consts::PI * u2;
    let (t, b) = onb(n);
    let x = r * phi.cos();
    let y = r * phi.sin();
    let z = (1.0 - u1).max(0.0).sqrt();
    (t * x + b * y + n * z).norm()
}

/// uniform direction inside a cone of half-angle `ang` around `axis`
#[inline(always)]
pub fn cone_dir(axis: V3, ang: f32, u1: f32, u2: f32) -> V3 {
    let cmax = ang.cos();
    let c = 1.0 - u1 * (1.0 - cmax);
    let s = (1.0 - c * c).max(0.0).sqrt();
    let phi = 2.0 * std::f32::consts::PI * u2;
    let (t, b) = onb(axis);
    (t * (s * phi.cos()) + b * (s * phi.sin()) + axis * c).norm()
}

#[inline(always)]
pub fn srgb_to_lin(c: f32) -> f32 {
    if c <= 0.04045 {
        c / 12.92
    } else {
        ((c + 0.055) / 1.055).powf(2.4)
    }
}

#[inline(always)]
pub fn lin_to_srgb(c: f32) -> f32 {
    let c = c.clamp(0.0, 1.0);
    if c <= 0.0031308 {
        c * 12.92
    } else {
        1.055 * c.powf(1.0 / 2.4) - 0.055
    }
}

#[inline(always)]
pub fn smoothstep(a: f32, b: f32, x: f32) -> f32 {
    let t = ((x - a) / (b - a)).clamp(0.0, 1.0);
    t * t * (3.0 - 2.0 * t)
}
