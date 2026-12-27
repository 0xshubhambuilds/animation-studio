mod math;
mod post;
mod render;
mod scene;

use math::*;
use rayon::prelude::*;
use render::*;
use scene::*;
use std::time::Instant;

fn arg<T: std::str::FromStr>(args: &[String], k: &str, d: T) -> T {
    for i in 0..args.len() {
        if args[i] == k && i + 1 < args.len() {
            if let Ok(v) = args[i + 1].parse::<T>() {
                return v;
            }
        }
    }
    d
}
fn flag(args: &[String], k: &str) -> bool {
    args.iter().any(|a| a == k)
}
fn sarg(args: &[String], k: &str, d: &str) -> String {
    for i in 0..args.len() {
        if args[i] == k && i + 1 < args.len() {
            return args[i + 1].clone();
        }
    }
    d.to_string()
}

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let models_p = sarg(&args, "--models", "models.bin");
    let mats_p = sarg(&args, "--mats", "materials.json");
    let frames = sarg(&args, "--frames", "frames");
    let outdir = sarg(&args, "--out", "out");
    let from: usize = arg(&args, "--from", 0);
    let to: usize = arg(&args, "--to", 0);
    let w: usize = arg(&args, "--w", 1080);
    let h: usize = arg(&args, "--h", 1920);
    let spp: usize = arg(&args, "--spp", 32);
    let maxd: u32 = arg(&args, "--diffuse", 2);
    let nodn = flag(&args, "--nodenoise");
    let skip = flag(&args, "--skip");
    let bloom: f32 = arg(&args, "--bloom", 0.05);
    let vig: f32 = arg(&args, "--vignette", 0.32);
    let sat: f32 = arg(&args, "--sat", 1.04);
    let grain: f32 = arg(&args, "--grain", 0.0);
    let exr = flag(&args, "--rawhdr");
    let stable = !flag(&args, "--animnoise");
    std::fs::create_dir_all(&outdir).ok();

    let t0 = Instant::now();
    let models = read_models(&models_p);
    let mats = read_materials(&mats_p);
    let nvox: usize = models.iter().map(|m| m.nvox).sum();
    eprintln!("loaded {} models ({} voxels), {} materials in {:.2}s", models.len(), nvox, mats.len(), t0.elapsed().as_secs_f32());
    let dn = if nodn { None } else { Some(post::Denoiser::new()) };

    for fi in from..=to {
        let outp = format!("{}/f{:05}.png", outdir, fi);
        if skip && std::path::Path::new(&outp).exists() {
            continue;
        }
        if !std::path::Path::new(&format!("{}/f{:05}.bin", frames, fi)).exists() {
            continue;
        }
        let tf = Instant::now();
        let mut fr = read_frame(&format!("{}/f{:05}.bin", frames, fi), &models);
        for sp in fr.spaces.iter_mut() {
            sp.skylut = render::build_skylut(&sp.env);
        }
        let tl = tf.elapsed().as_secs_f32();
        if flag(&args, "--bvhstats") {
            for (si, sp) in fr.spaces.iter().enumerate() {
                let leaves: Vec<u32> = sp.bvh.nodes.iter().filter(|n| n.count > 0).map(|n| n.count).collect();
                let mx = leaves.iter().max().cloned().unwrap_or(0);
                let tot: u32 = leaves.iter().sum();
                eprintln!("space {} prims {} nodes {} leaves {} maxleaf {} sumleaf {}", si, sp.prims.len(), sp.bvh.nodes.len(), leaves.len(), mx, tot);
                let r = &sp.bvh.nodes[0];
                eprintln!("  root lo {:?} hi {:?}", r.lo, r.hi);
            }
        }
        let window: Option<[f32; 12]> = {
            let wsv = sarg(&args, "--window", "");
            if wsv.is_empty() { None } else {
                let v: Vec<f32> = wsv.split(',').map(|x| x.trim().parse::<f32>().unwrap()).collect();
                let mut a = [0f32; 12];
                a.copy_from_slice(&v[..12]);
                Some(a)
            }
        };
        let st = Settings {
            window,
            w,
            h,
            spp,
            max_diffuse: maxd,
            max_spec: 4,
            frame_seed: if stable { 0 } else { fi as u32 * 7919 },
            clamp_indirect: 6.0,
        };
        let ctx = Ctx { models: &models, mats: &mats, fr: &fr, st: &st };
        let mut col = vec![0f32; w * h * 3];
        let mut alb = vec![0f32; w * h * 3];
        let mut nrm = vec![0f32; w * h * 3];
        let tr = Instant::now();
        col.par_chunks_mut(w * 3)
            .zip(alb.par_chunks_mut(w * 3))
            .zip(nrm.par_chunks_mut(w * 3))
            .enumerate()
            .for_each(|(y, ((crow, arow), nrow))| {
                let mut rng = Rng::new((y as u64) << 20 ^ (st.frame_seed as u64) << 40 ^ 0x5bd1e995);
                for x in 0..w {
                    let mut c = V3::ZERO;
                    let mut a = V3::ZERO;
                    let mut n = V3::ZERO;
                    for s in 0..spp {
                        let mut prng = Sampler::new(x, y, s, st.frame_seed);
                        let (sidx, ray) = camera_ray(&ctx, x, y, s, &mut rng);
                        let smp = trace_path(&ctx, sidx, ray, &mut prng);
                        c += smp.col;
                        a += smp.alb;
                        n += smp.nrm;
                    }
                    let inv = 1.0 / spp as f32;
                    crow[x * 3] = c.x * inv;
                    crow[x * 3 + 1] = c.y * inv;
                    crow[x * 3 + 2] = c.z * inv;
                    arow[x * 3] = a.x * inv;
                    arow[x * 3 + 1] = a.y * inv;
                    arow[x * 3 + 2] = a.z * inv;
                    let nn = n.norm();
                    nrow[x * 3] = nn.x;
                    nrow[x * 3 + 1] = nn.y;
                    nrow[x * 3 + 2] = nn.z;
                }
            });
        let trs = tr.elapsed().as_secs_f32();
        let td = Instant::now();
        let mut fin = col.clone();
        if let Some(d) = &dn {
            d.run(w, h, &mut col, &mut alb, &mut nrm, &mut fin);
        }
        let tds = td.elapsed().as_secs_f32();
        if exr {
            // raw linear float dump for analysis
            let mut bytes = Vec::with_capacity(fin.len() * 4);
            for v in &fin {
                bytes.extend_from_slice(&v.to_le_bytes());
            }
            std::fs::write(format!("{}/f{:05}.f32", outdir, fi), bytes).unwrap();
        }
        if flag(&args, "--probe") {
            // camera clearance: rays from the lens centre over the whole sphere (through portals)
            let nd = 2000usize;
            let cam = &fr.cam;
            let mut ds: Vec<f32> = (0..nd).into_par_iter().map(|i| {
                let k = i as f32 + 0.5;
                let z = 1.0 - 2.0 * k / nd as f32;
                let r = (1.0 - z * z).max(0.0).sqrt();
                let ph = k * 2.399963;
                let mut dd = v3(r * ph.cos(), z, r * ph.sin());
                let mut o = cam.p0;
                let mut sidx = cam.space;
                let mut acc = 0f32;
                for _hop in 0..3 {
                    let ray = Ray { o, d: dd, tau: 0.5, tms: (fr.time * 1000.0) as u16 };
                    let sp = &fr.spaces[sidx as usize];
                    let hit = sp.trace(&models, &ray, 1e-4, 1e7, false, true);
                    let th_ = hit.map(|h| h.t).unwrap_or(1e7);
                    if let Some((tp, wq)) = render::portal_hit_pub(&fr.portal, sidx, o, dd, th_) {
                        let (o2, d2) = render::portal_map(&fr.portal, sidx, wq, o + dd * tp, dd);
                        acc += tp;
                        o = o2;
                        dd = d2.norm();
                        sidx = 1 - sidx;
                        continue;
                    }
                    return acc + th_;
                }
                1e7
            }).collect();
            ds.sort_by(|a, b| a.partial_cmp(b).unwrap());
            let close = ds.iter().filter(|&&d| d < 0.35).count();
            println!("probe {} min {:.3} p1 {:.3} close {:.4}", fi, ds[0], ds[nd / 100], close as f32 / nd as f32);
            continue;
        }
        if flag(&args, "--aovpos") {
            // centre ray per pixel: first-hit position (x,y,z,hit) in the space where it hit
            let mut buf = vec![0f32; w * h * 4];
            buf.par_chunks_mut(w * 4).enumerate().for_each(|(y, row)| {
                for x in 0..w {
                    let cam = &fr.cam;
                    let aspect = w as f32 / h as f32;
                    let th = (cam.fovy.to_radians() * 0.5).tan();
                    let sx = ((x as f32 + 0.5) / w as f32 * 2.0 - 1.0) * th * aspect;
                    let sy = (1.0 - (y as f32 + 0.5) / h as f32 * 2.0) * th;
                    let mut d = cam.q0.rot(v3(sx, sy, -1.0)).norm();
                    let mut o = cam.p0;
                    if let Some(wv) = st.window {
                        let eye = v3(wv[0], wv[1], wv[2]);
                        let c = v3(wv[3], wv[4], wv[5]);
                        let u = v3(wv[6], wv[7], wv[8]);
                        let v = v3(wv[9], wv[10], wv[11]);
                        let fx = (x as f32 + 0.5) / w as f32 * 2.0 - 1.0;
                        let fy = 1.0 - (y as f32 + 0.5) / h as f32 * 2.0;
                        let pt = c + u * fx + v * fy;
                        o = pt;
                        d = (pt - eye).norm();
                    }
                    let mut dd = d;
                    let mut sidx = cam.space;
                    let mut out = [0f32; 4];
                    for _hop in 0..3 {
                        let ray = Ray { o, d: dd, tau: 0.5, tms: (fr.time * 1000.0) as u16 };
                        let sp = &fr.spaces[sidx as usize];
                        let hit = sp.trace(&models, &ray, 1e-4, 1e7, false, true);
                        let th_ = hit.map(|h| h.t).unwrap_or(1e7);
                        if let Some((tp, wq)) = render::portal_hit_pub(&fr.portal, sidx, o, dd, th_) {
                            let (o2, d2) = render::portal_map(&fr.portal, sidx, wq, o + dd * tp, dd);
                            o = o2;
                            dd = d2.norm();
                            sidx = 1 - sidx;
                            continue;
                        }
                        if let Some(hh) = hit {
                            let p = o + dd * hh.t;
                            out = [p.x, p.y, p.z, 1.0 + sidx as f32];
                        } else {
                            out = [dd.x, dd.y, dd.z, 0.0];
                        }
                        break;
                    }
                    row[x * 4..x * 4 + 4].copy_from_slice(&out);
                }
            });
            let mut bytes = Vec::with_capacity(buf.len() * 4);
            for v in &buf {
                bytes.extend_from_slice(&v.to_le_bytes());
            }
            std::fs::write(format!("{}/f{:05}.pos", outdir, fi), bytes).unwrap();
        }
        let env = &fr.spaces[fr.cam.space as usize].env;
        let g = post::Grade {
            exposure: env.exposure,
            bloom,
            vignette: vig,
            saturation: sat,
            shadow_tint: v3(0.006, -0.004, 0.018),
            highlight_tint: v3(0.012, 0.004, -0.010),
            grain,
            frame: fi as u32,
        };
        let rgb = post::finish(&fin, w, h, &g);
        let tmpp = format!("{}.part", outp);
        post::write_png(&tmpp, w, h, &rgb);
        std::fs::rename(&tmpp, &outp).unwrap();
        let nprims: usize = fr.spaces.iter().map(|s| s.prims.len()).sum();
        let pfh = render::PORTAL_FIRST_HITS.swap(0, std::sync::atomic::Ordering::Relaxed);
        eprintln!(
            "frame {} prims {} load {:.2}s render {:.2}s denoise {:.2}s total {:.2}s portal_first_hits {}",
            fi,
            nprims,
            tl,
            trs,
            tds,
            tf.elapsed().as_secs_f32(),
            pfh
        );
    }
}
