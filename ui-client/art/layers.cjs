// Draws each depth layer of the home scene as a black silhouette on transparent PNG.
// Usage: node layers.cjs <out-dir> <wide|tall> <scale>   (then run compose.py)
const { chromium } = require('playwright');
const fs = require('fs');
const [out, shape, scale = '1'] = process.argv.slice(2);
const size = shape === 'tall' ? [1170, 2400] : [2560, 1600];

function draw([W, H, shape, k]) {
  let seed = 11;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  const gauss = () => (rnd() + rnd() + rnd() + rnd() - 2) / 1.15;
  const tall = shape === 'tall';
  const hz = H * (tall ? .56 : .73);
  const u = tall ? H * .68 : H;
  const X = f => f * W;
  const layers = {};
  const layer = (name, paint) => {
    const c = document.createElement('canvas');
    c.width = W * k; c.height = H * k;
    const g = c.getContext('2d');
    g.scale(k, k);
    paint(g);
    layers[name] = c.toDataURL('image/png');
  };

  // A crown built from thousands of leaf-sized dabs, so its edge is irregular like real foliage.
  const crown = (g, x, y, r, dabs = 1500) => {
    const lobes = Array.from({ length: 9 }, () => [x + gauss() * r * .75, y + gauss() * r * .42, r * (.3 + rnd() * .3)]);
    for (const [lx, ly, lr] of lobes) {
      g.beginPath(); g.ellipse(lx, ly, lr * .86, lr * .68, 0, 0, 7); g.fill();
      for (let i = 0; i < dabs / 9; i++) {
        const a = rnd() * 6.283, d = lr * (.62 + Math.abs(gauss()) * .36);
        g.beginPath();
        g.ellipse(lx + Math.cos(a) * d, ly + Math.sin(a) * d * .8, r * (.012 + rnd() * .028), r * (.006 + rnd() * .014), rnd() * 3.140, 0, 7);
        g.fill();
      }
    }
  };
  const thicket = (g, x0, x1, base, low, high) => {
    // Fades out towards any end that stops inside the picture.
    const taper = x => Math.min(1, x0 < 0 ? 1 : .2 + (x - x0) / (high * 3), x1 > W ? 1 : .2 + (x1 - x) / (high * 3));
    for (let x = x0; x < x1; x += low * .3) {
      const h = (low + rnd() ** 1.600 * (high - low)) * taper(x);
      crown(g, x + gauss() * low * .3, base - h * .42, h * .5, 620);
    }
    g.fillRect(x0, base - low * .05, x1 - x0, low * .05 + 2);
  };
  // Betel nut and coconut palms: a leaning trunk and fronds with separate drooping leaflets.
  const palm = (g, x, base, h, lean = 0, spread = .2, fronds = 17) => {
    const tx = x + lean * h, ty = base - h, cx = x + lean * h * .25, cy = base - h * .55;
    g.lineCap = 'round';
    for (let i = 0; i < 26; i++) {
      const p = t => [(1 - t) ** 2 * x + 2 * t * (1 - t) * cx + t * t * tx, (1 - t) ** 2 * base + 2 * t * (1 - t) * cy + t * t * ty];
      const a = p(i / 26), b = p((i + 1) / 26);
      g.lineWidth = h * (.017 - .007 * i / 26);
      g.beginPath(); g.moveTo(...a); g.lineTo(...b); g.stroke();
    }
    for (let f = 0; f < fronds; f++) {
      const a = -Math.PI / 2 + (f / (fronds - 1) - .5) * 5 + gauss() * .16;
      const len = h * spread * (.85 + rnd() * .35);
      const ex = tx + Math.cos(a) * len, ey = ty + Math.sin(a) * len * .82 + len * .3;
      const mx = tx + Math.cos(a) * len * .55, my = ty + Math.sin(a) * len * .78 - len * .12;
      let prev = [tx, ty];
      for (let i = 1; i <= 34; i++) {
        const t = i / 34;
        const px = (1 - t) ** 2 * tx + 2 * t * (1 - t) * mx + t * t * ex;
        const py = (1 - t) ** 2 * ty + 2 * t * (1 - t) * my + t * t * ey;
        g.lineWidth = h * .0045 * (1.2 - t);
        g.beginPath(); g.moveTo(...prev); g.lineTo(px, py); g.stroke();
        const dir = Math.atan2(py - prev[1], px - prev[0]);
        const l = len * .2 * Math.sin(Math.PI * (.12 + t * .84)) * (.8 + rnd() * .4);
        g.lineWidth = h * .0024;
        for (const s of [-1, 1]) {
          const la = dir + s * (.9 - t * .35);
          g.beginPath(); g.moveTo(px, py);
          g.quadraticCurveTo(px + Math.cos(la) * l * .6, py + Math.sin(la) * l * .6, px + Math.cos(la) * l * .85, py + Math.sin(la) * l * .7 + l * .42);
          g.stroke();
        }
        prev = [px, py];
      }
    }
    for (let i = 0; i < 5; i++) { g.beginPath(); g.arc(tx + gauss() * h * .016, ty + h * .012 + rnd() * h * .014, h * .008, 0, 7); g.fill(); }
  };

  // Shat Gombuj Masjid, Bagerhat: a long low hall, rows of shallow domes, round corner towers.
  const mosque = (g, x, base, w) => {
    const h = w * .15;
    g.beginPath(); g.moveTo(x - w / 2, base); g.lineTo(x - w / 2, base - h);
    g.quadraticCurveTo(x, base - h * 1.140, x + w / 2, base - h); g.lineTo(x + w / 2, base); g.fill();
    for (const row of [1, 0]) for (let i = 0; i < 11; i++) {
      const dx = x + (i - 5) * w * .084 + row * w * .012, r = w * .038;
      g.beginPath(); g.ellipse(dx, base - h * 1.040 - row * w * .012, r, r * .86, 0, Math.PI, 0); g.fill();
      g.fillRect(dx - w * .0015, base - h * 1.040 - r * 1.150 - row * w * .012, w * .003, r * .4);
    }
    for (const s of [-1, 1]) {
      const tx = x + s * w * .505, tw = w * .05, th = h * 1.380;
      g.fillRect(tx - tw / 2, base - th, tw, th);
      g.fillRect(tx - tw * .58, base - th * .66, tw * 1.160, tw * .1);
      g.fillRect(tx - tw * .6, base - th, tw * 1.200, tw * .12);
      g.beginPath(); g.ellipse(tx, base - th, tw * .5, tw * .55, 0, Math.PI, 0); g.fill();
      g.fillRect(tx - w * .0015, base - th - tw * .8, w * .003, tw * .4);
    }
  };

  const mem = tall ? { x: X(.63), h: u * .285 } : { x: X(.7), h: u * .3 };
  // Jatiyo Smriti Soudho, Savar. Grey carries the shading of its seven nested walls.
  layer('memorial', g => {
    const walls = [[.13, 1], [.2, .84], [.28, .69], [.37, .55], [.47, .42], [.58, .305], [.7, .2]];
    walls.forEach(([w, h], i) => {
      for (const s of [-1, 1]) {
        const bw = w * mem.h, ah = h * mem.h;
        const shade = g.createLinearGradient(mem.x, hz - ah, mem.x + s * bw * .6, hz);
        const dim = i % 2 ? .78 : 1, a = (s < 0 ? 168 : 58) * dim, b = (s < 0 ? 74 : 0) * dim;
        shade.addColorStop(0, `rgb(${a},${a},${a})`); shade.addColorStop(1, `rgb(${b},${b},${b})`);
        g.fillStyle = shade;
        g.beginPath(); g.moveTo(mem.x, hz - ah);
        g.bezierCurveTo(mem.x + s * bw * .1, hz - ah * .62, mem.x + s * bw * .42, hz - ah * .2, mem.x + s * bw, hz);
        g.lineTo(mem.x, hz); g.fill();
      }
    });
  });

  layer('far', g => {
    thicket(g, -40, W + 40, hz, u * .03, u * .062);
    mosque(g, X(tall ? .12 : .27), hz - u * .028, u * (tall ? .3 : .4));
    thicket(g, -40, W + 40, hz, u * .018, u * .036);
  });
  layer('mid', g => {
    const [a, b] = tall ? [.34, .8] : [.4, .8];
    thicket(g, -60, X(a), hz + u * .004, u * .045, u * .088);
    thicket(g, X(b), W + 60, hz + u * .004, u * .045, u * .092);
    thicket(g, X(a) - 20, X(b) + 20, hz + u * .002, u * .012, u * .026);
    for (const [x, h, l] of tall
      ? [[.04, .15, .05], [.15, .125, -.06], [.27, .1, .04], [.9, .16, -.05], [.98, .13, .03]]
      : [[.14, .15, .05], [.185, .175, -.04], [.225, .13, .06], [.345, .115, -.05], [.37, .095, .04], [.815, .13, .05], [.85, .165, -.04], [.895, .14, .05]])
      palm(g, X(x), hz, u * h, l);
  });
  layer('near', g => {
    const ground = (x0, x1, rise) => {
      g.beginPath(); g.moveTo(x0, hz + u * .05);
      g.bezierCurveTo(x0 + (x1 - x0) * .4, hz + u * .05 - rise, x0 + (x1 - x0) * .72, hz + u * .012, x1, hz + u * .012);
      g.lineTo(x0, hz - u * .01); g.fill();
    };
    if (tall) {
      ground(-60, X(.3), 0); ground(W + 60, X(.9), 0);
      thicket(g, -80, X(.08), hz + u * .012, u * .05, u * .12);
      palm(g, X(-.01), hz + u * .02, u * .33, .07, .22);
      palm(g, X(.1), hz + u * .016, u * .235, -.05, .23);
    } else {
      ground(-60, X(.27), 0); ground(W + 60, X(.84), 0);
      thicket(g, -80, X(.12), hz + u * .014, u * .07, u * .15);
      thicket(g, X(.93), W + 80, hz + u * .014, u * .06, u * .15);
      palm(g, X(.118), hz + u * .016, u * .33, .07, .2);
      palm(g, X(.158), hz + u * .016, u * .22, -.06, .22);
      palm(g, X(.06), hz + u * .016, u * .42, -.04, .18);
      palm(g, X(.9), hz + u * .016, u * .27, -.08, .21);
      palm(g, X(.945), hz + u * .016, u * .37, .05, .19);
    }
  });
  layer('boat', g => {
    const s = u * (tall ? .00094 : .00082), x = X(tall ? .4 : .47), y = hz + u * (tall ? .075 : .062);
    g.translate(x, y); g.scale(s, s);
    g.beginPath(); g.moveTo(-142, -24);
    g.bezierCurveTo(-96, 2, -44, 4, 0, 4); g.bezierCurveTo(50, 4, 104, -2, 152, -34);
    g.bezierCurveTo(118, 8, 78, 16, 40, 17); g.lineTo(-50, 17); g.bezierCurveTo(-92, 16, -120, 4, -142, -24); g.fill();
    g.beginPath(); g.moveTo(-56, 6); g.bezierCurveTo(-54, -32, 18, -32, 22, 6); g.fill();
    // Boatman leaning on the pole.
    g.beginPath(); g.ellipse(91, -66, 4.600, 5.400, .2, 0, 7); g.fill();
    g.beginPath(); g.moveTo(86, -59); g.bezierCurveTo(94, -62, 99, -58, 99, -50); g.lineTo(96, -32); g.lineTo(100, -4); g.lineTo(95, -3); g.lineTo(90, -26); g.lineTo(84, -2); g.lineTo(79, -3); g.lineTo(84, -32); g.closePath(); g.fill();
    g.lineWidth = 3.600; g.lineCap = 'round'; g.beginPath(); g.moveTo(96, -54); g.lineTo(108, -46); g.lineTo(115, -56); g.stroke();
    g.beginPath(); g.moveTo(90, -54); g.lineTo(103, -40); g.lineTo(111, -42); g.stroke();
    g.lineWidth = 2; g.beginPath(); g.moveTo(125, -98); g.lineTo(96, 30); g.stroke();
  });
  // Kash, the plumed grass of autumn riverbanks, close to the viewer.
  layer('front', g => {
    g.lineCap = 'round';
    const clump = (x0, x1, n, min, max, side) => {
      for (let i = 0; i < n; i++) {
        const t = rnd(), x = x0 + (x1 - x0) * t;
        const h = u * (min + (max - min) * (side < 0 ? 1 - t : t) * (.6 + rnd() * .5));
        const lean = (-side * .12 + gauss() * .16) * h;
        const bottom = H + 10, tx = x + lean, ty = bottom - h;
        g.lineWidth = u * .0016;
        g.beginPath(); g.moveTo(x, bottom); g.quadraticCurveTo(x, bottom - h * .6, tx, ty); g.stroke();
        if (i % 3 === 0) {
          const pl = h * .27, dir = Math.atan2(-h * .5, lean);
          for (let j = 0; j < 90; j++) {
            const q = rnd(), sx = tx + Math.cos(dir) * pl * (q - .55), sy = ty + Math.sin(dir) * pl * (q - .55);
            const w = pl * .13 * Math.sin(Math.PI * Math.min(1, .12 + q * .88));
            g.lineWidth = u * .0008;
            g.beginPath(); g.moveTo(sx, sy); g.lineTo(sx + gauss() * w * 1.500 + w * .5, sy - rnd() * w * 1.300); g.stroke();
          }
        } else {
          g.lineWidth = u * .0022;
          g.beginPath(); g.moveTo(x, bottom); g.quadraticCurveTo(x + lean * .2, bottom - h * .7, x + lean * 2.300, bottom - h * .62); g.stroke();
        }
      }
    };
    if (tall) { clump(-20, X(.3), 46, .04, .2, -1); clump(X(.75), W + 20, 40, .04, .18, 1); }
    else { clump(-20, X(.27), 90, .03, .24, -1); clump(X(.76), W + 20, 84, .03, .22, 1); }
  });
  return { layers, meta: { W: W * k, H: H * k, hz: hz * k, u: u * k, mem: { x: mem.x * k, h: mem.h * k } } };
}

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const { layers, meta } = await page.evaluate(draw, [...size, shape, Number(scale)]);
  fs.mkdirSync(out, { recursive: true });
  for (const [name, url] of Object.entries(layers)) {
    fs.writeFileSync(`${out}/${name}.png`, Buffer.from(url.split(',')[1], 'base64'));
  }
  fs.writeFileSync(`${out}/meta.json`, JSON.stringify(meta));
  await browser.close();
})();
