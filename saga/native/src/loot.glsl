  else if (kind == 14) { vec2 c = cells(p * 420.), d = cells(p * 1100. + 7.); float n = fbm(vRestPosition * 90.), open = smoothstep(.30, .05, c.x) * .6 + smoothstep(.30, .05, d.x) * .4;
    s.color = mix(vec3(.90, .80, .58), vec3(.97, .93, .82), n) * (1. - .22 * open); s.rough = .62; s.metal = 0.; s.height = .0007 * n - .0004 * open; s.sheen = .25; s.coat = .25; }
  else if (kind == 15) { float n = fbm(vRestPosition * 38.), f = fbm(vRestPosition * 170.), char_ = smoothstep(.56, .74, fbm(vRestPosition * 52. + 9.));
    s.color = mix(vec3(.17, .050, .014), vec3(.46, .175, .045), n); s.color = mix(s.color, vec3(.035, .014, .008), char_ * .75); s.color *= .8 + .4 * f;
    s.rough = .24 + .30 * f + .2 * char_; s.metal = 0.; s.height = .0016 * (n - .5) + .0006 * f; s.sheen = 0.; s.coat = .9; }
  else if (kind == 16) { float f = fbm(vRestPosition * vec3(240., 34., 240.)), n = fbm(vRestPosition * 60.);
    s.color = mix(vec3(.40, .135, .085), vec3(.66, .36, .23), f) * (.8 + .4 * n); s.rough = .42; s.metal = 0.; s.height = .0013 * f; s.sheen = 0.; s.coat = .35; }
  else if (kind == 17) { float n = fbm(vRestPosition * vec3(90., 20., 90.)); s.color = mix(vec3(.52, .40, .25), vec3(.80, .71, .54), n); s.rough = .42; s.metal = 0.; s.height = .0004 * n; s.sheen = 0.; s.coat = .3; }
  else if (kind == 18) { float n = fbm(vRestPosition * vec3(120., 22., 120.)), blush = smoothstep(.35, .75, fbm(vRestPosition * 21. + 4.)), dots = smoothstep(.10, .04, cells(p * 230.).x);
    s.color = mix(vec3(1.0, .60, .075), vec3(.86, .27, .035), blush * .75) * (.86 + .25 * n) + dots * .16; s.rough = .20; s.metal = .45; s.height = .00005 * n; s.sheen = 0.; s.coat = 1.; }
  else if (kind == 19) { float n = fbm(vRestPosition * 210.); s.color = mix(vec3(.93, .82, .50), vec3(.99, .95, .76), n); s.rough = .38; s.metal = 0.; s.height = .0004 * n; s.sheen = 0.; s.coat = .4; }
  else if (kind == 20) { float n = fbm(vRestPosition * 45.), flour = smoothstep(.50, .72, fbm(vRestPosition * 31. + 2.)) * (.6 + .4 * fbm(vRestPosition * 420.)); s.color = mix(vec3(.30, .125, .036), vec3(.62, .33, .11), n); s.color = mix(s.color, vec3(.86, .78, .64), flour * .55);
    s.rough = .72; s.metal = 0.; s.height = .0012 * n + .0003 * fbm(vRestPosition * 300.); s.sheen = .1; s.coat = 0.; }
  else if (kind == 21) { vec2 c = cells(p * 260.); float hole = smoothstep(.36, .10, c.x); s.color = mix(vec3(.86, .70, .46), vec3(.95, .84, .62), fbm(vRestPosition * 160.)) * (1. - .45 * hole); s.rough = .92; s.metal = 0.; s.height = -.0014 * hole; s.sheen = .2; s.coat = 0.; }
  else if (kind == 22) { vec2 q = p * vec2(150., 170.); q.x += .5 * mod(floor(q.y), 2.); vec2 f = fract(q) - vec2(.5, .15); float rim = smoothstep(.30, .52, length(f * vec2(1., .8))), n = fbm(vRestPosition * 40.);
    s.color = mix(vec3(.50, .31, .11), vec3(.17, .085, .032), rim) * (.65 + .7 * n); s.rough = .32 + .2 * rim; s.metal = .50; s.height = .0006 * (1. - rim); s.sheen = 0.; s.coat = .7; }
  else if (kind == 23) { float n = fbm(vRestPosition * vec3(60., 12., 60.)), f = fbm(vRestPosition * vec3(420., 26., 420.)), pale = smoothstep(-.02, .10, vRestPosition.y + .06 * (n - .5)) * (1. - .75 * smoothstep(.09, .17, vRestPosition.y));
    s.color = mix(vec3(.050, .030, .020), vec3(.62, .47, .29), pale) * (.70 + .55 * f); s.rough = .26 + .14 * f; s.metal = 0.; s.height = .0003 * f; s.sheen = 0.; s.coat = .8; }
  else if (kind == 24) { float barb = fract((p.y - abs(p.x) * 1.5) * 900.), n = fbm(vRestPosition * 70.), root = smoothstep(.055, .0, p.y); s.color = mix(vec3(.80, .77, .71), vec3(.96, .94, .90), n) * (.80 + .20 * smoothstep(0., .5, barb)); s.color = mix(s.color, vec3(.55, .43, .30), root * .35);
    s.rough = .62; s.metal = 0.; s.height = .00022 * smoothstep(0., .6, barb); s.sheen = .35; s.coat = 0.; }
  else if (kind == 25) { float barb = fract((p.y - abs(p.x) * 1.5) * 900.), n = fbm(vRestPosition * 55.); s.color = mix(vec3(.010, .011, .016), vec3(.030, .040, .075), n) * (.75 + .35 * smoothstep(0., .5, barb));
    s.rough = .30 + .15 * n; s.metal = .25; s.height = .0002 * smoothstep(0., .6, barb); s.sheen = .15; s.coat = .55; }
  else if (kind == 26) { float n = fbm(vRestPosition * 45.), f = fbm(vec3(p * vec2(60., 900.), 1.)); s.color = mix(vec3(.16, .105, .062), vec3(.52, .41, .28), .25 + .75 * n) * (.65 + .55 * f); s.rough = .48 + .2 * f; s.metal = 0.; s.height = .0007 * f; s.sheen = 0.; s.coat = .25; }
