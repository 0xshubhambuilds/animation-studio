// Denoise (Intel OIDN), bloom, tonemap, grade, dither, PNG output.
#![allow(dead_code)]
use crate::math::*;
use rayon::prelude::*;
use std::ffi::{c_char, c_void, CStr, CString};

#[link(name = "OpenImageDenoise")]
extern "C" {
    fn oidnNewDevice(t: i32) -> *mut c_void;
    fn oidnCommitDevice(d: *mut c_void);
    fn oidnNewFilter(d: *mut c_void, t: *const c_char) -> *mut c_void;
    fn oidnSetSharedFilterImage(
        f: *mut c_void,
        name: *const c_char,
        ptr: *mut c_void,
        fmt: i32,
        w: usize,
        h: usize,
        off: usize,
        ps: usize,
        rs: usize,
    );
    fn oidnSetFilterBool(f: *mut c_void, name: *const c_char, v: bool);
    fn oidnSetFilterInt(f: *mut c_void, name: *const c_char, v: i32);
    fn oidnCommitFilter(f: *mut c_void);
    fn oidnExecuteFilter(f: *mut c_void);
    fn oidnGetDeviceError(d: *mut c_void, msg: *mut *const c_char) -> i32;
    fn oidnReleaseFilter(f: *mut c_void);
}

pub struct Denoiser {
    dev: *mut c_void,
}
unsafe impl Send for Denoiser {}
unsafe impl Sync for Denoiser {}

impl Denoiser {
    pub fn new() -> Denoiser {
        unsafe {
            let dev = oidnNewDevice(1);
            oidnCommitDevice(dev);
            let d = Denoiser { dev };
            d.check("device");
            d
        }
    }
    fn check(&self, what: &str) {
        unsafe {
            let mut msg: *const c_char = std::ptr::null();
            let e = oidnGetDeviceError(self.dev, &mut msg);
            if e != 0 {
                let s = if msg.is_null() { "?".to_string() } else { CStr::from_ptr(msg).to_string_lossy().to_string() };
                panic!("OIDN error {} at {}: {}", e, what, s);
            }
        }
    }
    /// color/albedo/normal are w*h*3 f32; writes result into `out`
    pub fn run(&self, w: usize, h: usize, color: &mut [f32], albedo: &mut [f32], normal: &mut [f32], out: &mut [f32]) {
        unsafe {
            let rt = CString::new("RT").unwrap();
            let f = oidnNewFilter(self.dev, rt.as_ptr());
            let nm = |s: &str| CString::new(s).unwrap();
            let (c, a, n, o) = (nm("color"), nm("albedo"), nm("normal"), nm("output"));
            oidnSetSharedFilterImage(f, c.as_ptr(), color.as_mut_ptr() as *mut c_void, 3, w, h, 0, 0, 0);
            oidnSetSharedFilterImage(f, a.as_ptr(), albedo.as_mut_ptr() as *mut c_void, 3, w, h, 0, 0, 0);
            oidnSetSharedFilterImage(f, n.as_ptr(), normal.as_mut_ptr() as *mut c_void, 3, w, h, 0, 0, 0);
            oidnSetSharedFilterImage(f, o.as_ptr(), out.as_mut_ptr() as *mut c_void, 3, w, h, 0, 0, 0);
            let hdr = nm("hdr");
            oidnSetFilterBool(f, hdr.as_ptr(), true);
            let q = nm("quality");
            oidnSetFilterInt(f, q.as_ptr(), 6);
            oidnCommitFilter(f);
            self.check("commit");
            oidnExecuteFilter(f);
            self.check("execute");
            oidnReleaseFilter(f);
        }
    }
}

fn blur_sep(img: &mut Vec<f32>, w: usize, h: usize, r: usize) {
    // gaussian sigma ~ r/2, separable
    let sigma = (r as f32 * 0.5).max(0.5);
    let k: Vec<f32> = (0..=r).map(|i| (-((i * i) as f32) / (2.0 * sigma * sigma)).exp()).collect();
    let norm: f32 = k[0] + 2.0 * k[1..].iter().sum::<f32>();
    let k: Vec<f32> = k.iter().map(|x| x / norm).collect();
    let src = img.clone();
    // horizontal
    let mut tmp = vec![0f32; w * h * 3];
    tmp.par_chunks_mut(w * 3).enumerate().for_each(|(y, row)| {
        for x in 0..w {
            let mut acc = [0f32; 3];
            for i in -(r as i32)..=(r as i32) {
                let xx = (x as i32 + i).clamp(0, w as i32 - 1) as usize;
                let wt = k[i.unsigned_abs() as usize];
                let o = (y * w + xx) * 3;
                acc[0] += src[o] * wt;
                acc[1] += src[o + 1] * wt;
                acc[2] += src[o + 2] * wt;
            }
            row[x * 3] = acc[0];
            row[x * 3 + 1] = acc[1];
            row[x * 3 + 2] = acc[2];
        }
    });
    img.par_chunks_mut(w * 3).enumerate().for_each(|(y, row)| {
        for x in 0..w {
            let mut acc = [0f32; 3];
            for i in -(r as i32)..=(r as i32) {
                let yy = (y as i32 + i).clamp(0, h as i32 - 1) as usize;
                let wt = k[i.unsigned_abs() as usize];
                let o = (yy * w + x) * 3;
                acc[0] += tmp[o] * wt;
                acc[1] += tmp[o + 1] * wt;
                acc[2] += tmp[o + 2] * wt;
            }
            row[x * 3] = acc[0];
            row[x * 3 + 1] = acc[1];
            row[x * 3 + 2] = acc[2];
        }
    });
}

fn down2(src: &[f32], w: usize, h: usize) -> (Vec<f32>, usize, usize) {
    let nw = (w / 2).max(1);
    let nh = (h / 2).max(1);
    let mut out = vec![0f32; nw * nh * 3];
    out.par_chunks_mut(nw * 3).enumerate().for_each(|(y, row)| {
        for x in 0..nw {
            for c in 0..3 {
                let mut s = 0.0;
                for (dx, dy) in [(0, 0), (1, 0), (0, 1), (1, 1)] {
                    let xx = (2 * x + dx).min(w - 1);
                    let yy = (2 * y + dy).min(h - 1);
                    s += src[(yy * w + xx) * 3 + c];
                }
                row[x * 3 + c] = s * 0.25;
            }
        }
    });
    (out, nw, nh)
}

fn sample_bilinear(img: &[f32], w: usize, h: usize, u: f32, v: f32, c: usize) -> f32 {
    let x = (u * w as f32 - 0.5).clamp(0.0, (w - 1) as f32);
    let y = (v * h as f32 - 0.5).clamp(0.0, (h - 1) as f32);
    let x0 = x.floor() as usize;
    let y0 = y.floor() as usize;
    let x1 = (x0 + 1).min(w - 1);
    let y1 = (y0 + 1).min(h - 1);
    let fx = x - x0 as f32;
    let fy = y - y0 as f32;
    let a = img[(y0 * w + x0) * 3 + c];
    let b = img[(y0 * w + x1) * 3 + c];
    let cc = img[(y1 * w + x0) * 3 + c];
    let d = img[(y1 * w + x1) * 3 + c];
    a * (1.0 - fx) * (1.0 - fy) + b * fx * (1.0 - fy) + cc * (1.0 - fx) * fy + d * fx * fy
}

pub struct Grade {
    pub exposure: f32,
    pub bloom: f32,
    pub vignette: f32,
    pub saturation: f32,
    pub shadow_tint: V3,
    pub highlight_tint: V3,
    pub grain: f32,
    pub frame: u32,
}

#[inline(always)]
fn aces(c: V3) -> V3 {
    let a = v3(
        0.59719 * c.x + 0.35458 * c.y + 0.04823 * c.z,
        0.07600 * c.x + 0.90834 * c.y + 0.01566 * c.z,
        0.02840 * c.x + 0.13383 * c.y + 0.83777 * c.z,
    );
    let f = |v: f32| (v * (v + 0.0245786) - 0.000090537) / (v * (0.983729 * v + 0.4329510) + 0.238081);
    let b = v3(f(a.x), f(a.y), f(a.z));
    v3(
        1.60475 * b.x - 0.53108 * b.y - 0.07367 * b.z,
        -0.10208 * b.x + 1.10813 * b.y - 0.00605 * b.z,
        -0.00327 * b.x - 0.07276 * b.y + 1.07602 * b.z,
    )
}

/// HDR linear -> 8-bit sRGB with bloom, ACES, grade, vignette, dither.
pub fn finish(img: &[f32], w: usize, h: usize, g: &Grade) -> Vec<u8> {
    // bloom pyramid
    let mut bloom = vec![0f32; w * h * 3];
    if g.bloom > 0.0 {
        let mut levels: Vec<(Vec<f32>, usize, usize)> = Vec::new();
        let (mut cur, mut cw, mut ch) = down2(img, w, h);
        for _ in 0..6 {
            let mut b = cur.clone();
            blur_sep(&mut b, cw, ch, 3);
            levels.push((b, cw, ch));
            let (n, nw, nh) = down2(&cur, cw, ch);
            cur = n;
            cw = nw;
            ch = nh;
            if cw < 8 || ch < 8 {
                break;
            }
        }
        let weights = [0.30f32, 0.25, 0.18, 0.12, 0.09, 0.06];
        bloom.par_chunks_mut(w * 3).enumerate().for_each(|(y, row)| {
            let v = (y as f32 + 0.5) / h as f32;
            for x in 0..w {
                let u = (x as f32 + 0.5) / w as f32;
                for c in 0..3 {
                    let mut s = 0.0;
                    for (i, (l, lw, lh)) in levels.iter().enumerate() {
                        s += weights[i.min(5)] * sample_bilinear(l, *lw, *lh, u, v, c);
                    }
                    row[x * 3 + c] = s;
                }
            }
        });
    }
    let ex = 2f32.powf(g.exposure);
    let mut out = vec![0u8; w * h * 3];
    out.par_chunks_mut(w * 3).enumerate().for_each(|(y, row)| {
        for x in 0..w {
            let o = (y * w + x) * 3;
            let mut c = v3(img[o], img[o + 1], img[o + 2]);
            let b = v3(bloom[o], bloom[o + 1], bloom[o + 2]);
            c = c.lerp(b, g.bloom);
            c = c * ex;
            // vignette (elliptical, soft)
            let u = (x as f32 + 0.5) / w as f32 - 0.5;
            let v = (y as f32 + 0.5) / h as f32 - 0.5;
            let r2 = (u * u * 1.6 + v * v * 0.9) * 2.0;
            let vig = 1.0 - g.vignette * smoothstep(0.15, 1.0, r2);
            c = c * vig;
            let mut t = aces(c.max(V3::ZERO));
            // grade: split tone
            let lum = t.luma().clamp(0.0, 1.0);
            let sh = (1.0 - lum).powf(2.0);
            let hi = lum.powf(2.0);
            t = t + g.shadow_tint * sh + g.highlight_tint * hi;
            let l2 = t.luma();
            t = V3::splat(l2).lerp(t, g.saturation);
            // dither + grain (triangular, deterministic per frame)
            let h1 = hash3(x as i32, y as i32, g.frame as i32, 4242);
            let h2 = hash_u32(h1);
            let n1 = (h1 >> 8) as f32 / 16777216.0;
            let n2 = (h2 >> 8) as f32 / 16777216.0;
            let tri = n1 + n2 - 1.0;
            for (ci, val) in [t.x, t.y, t.z].iter().enumerate() {
                let s = lin_to_srgb(*val) * 255.0 + tri * (0.7 + g.grain * 255.0);
                row[x * 3 + ci] = s.round().clamp(0.0, 255.0) as u8;
            }
        }
    });
    out
}

pub fn write_png(path: &str, w: usize, h: usize, rgb: &[u8]) {
    let f = std::fs::File::create(path).unwrap();
    let bw = std::io::BufWriter::new(f);
    let mut enc = png::Encoder::new(bw, w as u32, h as u32);
    enc.set_color(png::ColorType::Rgb);
    enc.set_depth(png::BitDepth::Eight);
    enc.set_compression(png::Compression::Fast);
    let mut wr = enc.write_header().unwrap();
    wr.write_image_data(rgb).unwrap();
}
