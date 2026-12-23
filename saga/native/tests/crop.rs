use sigrid::net::{Crop, Image};

const FILL: u8 = 114;

fn sampled(crop: &Crop, image: &Image, [column, row]: [usize; 2], channel: usize) -> f32 {
    let (step, last) = (1.0 / crop.scale, [image.wide as f32 - 1.0, image.high as f32 - 1.0]);
    let taps = (step.ceil() as usize).clamp(1, 6);
    let place = |i: usize, tap: usize, axis: usize| (i as f32 + (tap as f32 + 0.5) / taps as f32 - 0.5) * step + crop.shift[axis];
    let mut sum = 0.0;
    for down in 0..taps {
        for across in 0..taps {
            let (x, y) = (place(column, across, 0), place(row, down, 1));
            let x = if crop.mirrored { last[0] - x } else { x };
            sum += if x < 0.0 || y < 0.0 || x >= last[0] || y >= last[1] {
                FILL as f32
            } else {
                let tone = |x: usize, y: usize| image.pixels[(y * image.wide + x) * 3 + channel] as f32;
                let (u, v, s, t) = (x as usize, y as usize, x.fract(), y.fract());
                (tone(u, v) * (1.0 - s) + tone(u + 1, v) * s) * (1.0 - t) + (tone(u, v + 1) * (1.0 - s) + tone(u + 1, v + 1) * s) * t
            };
        }
    }
    sum / (taps * taps) as f32
}

#[test]
fn crop_equals_its_definition() {
    let mut luck = 7u32;
    let mut next = || { luck = luck.wrapping_mul(1664525).wrapping_add(1013904223); (luck >> 24) as u8 };
    let image = Image { wide: 160, high: 90, pixels: (0..160 * 90 * 3).map(|_| next()).collect() };
    for (centre, extent) in [([80.0, 45.0], 40.0), ([81.3, 80.2], 121.7), ([5.5, 4.0], 60.0), ([150.0, 40.0], 200.0), ([400.0, 40.0], 50.0)] {
        for mirrored in [false, true] {
            let mut crop = Crop::around(centre, extent, 48);
            crop.mirrored = mirrored;
            let mut out = vec![0; 48 * 32 * 3];
            crop.cut(&image, [48, 32], FILL, &mut out);
            for (k, &v) in out.iter().enumerate() {
                let want = sampled(&crop, &image, [k / 3 % 48, k / 3 / 48], k % 3);
                assert!((v as f32 - want).abs() < 0.51, "{centre:?} {extent} {mirrored} pixel {k}: {v} instead of {want}");
            }
        }
    }
}
