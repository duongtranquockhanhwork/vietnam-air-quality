"use strict";
// The skyline behind the number of the day. It is an illustration, but the haze follows a real
// rule (Koschmieder): what stands d km away keeps exp(-b * d) of its contrast, and b grows with
// the amount of fine dust in the air.

const HAZE_PER_KM = 0.006; // b for each µg/m³ of PM2.5; an assumed middle value for humid air
const AIR = { sky: 6, far: 5, middle: 2.5, near: 0.5 }; // km of air added in front of each layer

const part = (tone, d) => svg("path", { class: tone, d });
const block = (tone, x, y, width, height) => part(tone, `M${x} ${y}h${width}v${height}h${-width}z`);

/** A fixed pattern of windows, the same on every visit. About a third have the light on. */
function windows(x, y, width, height, step = 9) {
  let seed = x * 31 + y * 17 + 7;
  const random = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
  const panes = { pane: "", light: "" };
  for (let top = y + 6; top < y + height - 8; top += step + 2) {
    for (let left = x + 4; left < x + width - 5; left += step) {
      panes[random() < 0.35 ? "light" : "pane"] += `M${left} ${top}h3.4v5h-3.4z`;
    }
  }
  return Object.entries(panes).map(([tone, d]) => part(tone, d));
}

/** An office tower standing on the ground line; slant lowers one side of its roof. */
function tower(tone, x, top, width, slant = 0) {
  const [left, right] = [top + Math.max(-slant, 0), top + Math.max(slant, 0)];
  return [
    part(tone, `M${x} 400V${left}L${x + width} ${right}V400z`),
    ...windows(x, Math.max(left, right), width, 400 - Math.max(left, right)),
  ];
}

/** Rows of narrow town houses, [x, top, width, roof], where the roof is flat or a gable. */
const houses = (tone, list) => list.map(([x, top, width, gable]) => [
  part(tone, gable
    ? `M${x} 400V${top}l${width / 2} ${-gable}l${width / 2} ${gable}V400z`
    : `M${x} 400V${top}h${width}V400z`),
  ...windows(x, top, width, 60, 8),
]);

const tree = (x, ground, size) => [
  part("trunk", `M${x - size * 0.06} ${ground}v${-size * 0.7}h${size * 0.12}v${size * 0.7}z`),
  ...[[0, 0.95, 0.42], [-0.34, 0.72, 0.34], [0.36, 0.74, 0.33], [0.02, 0.62, 0.36]].map(
    ([dx, up, radius]) => svg("circle", {
      class: "leaf", cx: x + dx * size, cy: ground - up * size, r: radius * size,
    }),
  ),
];

/** Doorways with a round top, spread evenly along a wall. */
const arches = (x, base, width, count, size, height) =>
  Array.from({ length: count }, (_, i) => {
    const left = x + (width / count) * (i + 0.5) - size / 2;
    return part("door", `M${left} ${base}v${-height}a${size / 2} ${size / 2} 0 0 1 ${size} 0v${height}z`);
  });

function hanoi() {
  // Long Bien bridge: the top chord rises to a peak over every pier.
  const peaks = [60, 210, 360, 510];
  const bridge = peaks.flatMap((x) => [
    block("stone", x - 5, 330, 10, 70),
    part("steel", `M${x - 75} 318Q${x - 24} 312 ${x} 268Q${x + 24} 312 ${x + 75} 318`),
    part("steel", [-60, -45, -30, -15, 0, 15, 30, 45, 60].map((dx) => {
      const top = 268 + 50 * (1 - (1 - Math.abs(dx) / 75) ** 1.7);
      return `M${x + dx} 330V${top}L${x + dx + (dx < 0 ? 15 : -15) * (dx === 0 ? 0 : 1)} 330`;
    }).join("")),
  ]);
  return {
    far: [
      ...tower("far", 742, 250, 40), ...tower("far", 790, 232, 34, 14),
      // Lotte Center, narrower towards the top
      part("far", "M868 400C870 320 874 230 876 172Q894 158 912 172C914 230 918 320 920 400z"),
      ...windows(876, 180, 36, 210),
      // Keangnam: the tall tower and its two shorter ones
      ...tower("far", 966, 196, 32), ...tower("far", 1064, 196, 32),
      part("far", "M1008 400V96l6-16h8l3 12h14l3-12h8l6 16V400z"),
      ...windows(1008, 104, 48, 296),
      ...tower("far", 1116, 244, 36, -12), ...tower("far", 1160, 214, 40),
      ...tower("far", 640, 276, 36), ...tower("far", 690, 262, 40, -10),
    ],
    middle: [
      part("steel deck", "M0 324H590"), ...bridge,
      // Flag tower: three terraces, the shaft, the lantern and the flag
      block("brick", 640, 352, 116, 48), block("brick", 654, 328, 88, 26),
      block("brick", 668, 306, 60, 24), part("brick", "M686 306L690 226H706L710 306z"),
      block("brick", 686, 212, 24, 15), part("brick", "M684 212L698 202L712 212z"),
      part("steel", "M698 202V150"), block("red", 698, 150, 42, 27),
      part("gold", "M719 155l2.3 6h6.4l-5.2 3.9 2 6.2-5.5-3.8-5.5 3.8 2-6.2-5.2-3.9h6.4z"),
      ...houses("middle", [
        [770, 330, 30, 12], [800, 316, 26, 0], [826, 338, 32, 14], [1090, 326, 28, 0],
        [1118, 310, 26, 10], [1144, 334, 30, 0], [1174, 320, 26, 12],
      ]).flat(),
    ],
    near: [
      part("shore", "M0 372Q160 356 330 362T640 360T900 358T1200 352V400H0z"),
      block("water", 0, 372, 1200, 28),
      // The Huc bridge
      ...[120, 156, 192, 228, 264].map((x) => block("red", x, 350 - 12 * Math.sin((x - 90) / 210 * Math.PI), 4, 34)),
      part("red", "M84 356Q194 318 306 356V350Q194 312 84 350z"),
      part("rail", "M84 344Q194 304 306 344"),
      ...tree(40, 372, 62), ...tree(338, 370, 54), ...tree(384, 370, 40),
      // Turtle tower on its islet
      part("shore", "M846 380Q900 358 960 366T1052 380z"),
      block("plaster", 902, 326, 92, 42), ...arches(902, 368, 92, 3, 17, 18),
      block("trim", 897, 321, 102, 6), block("plaster", 912, 293, 72, 28),
      ...arches(912, 321, 72, 3, 13, 11), block("trim", 907, 288, 82, 6),
      block("plaster", 927, 266, 42, 22), svg("circle", { class: "door", cx: 948, cy: 277, r: 5.5 }),
      part("roof", "M914 268Q926 264 934 250H962Q970 264 982 268z"),
      part("roof", "M944 250L948 240L952 250z"),
      ...tree(1150, 384, 128), ...tree(1078, 378, 50),
    ],
  };
}

function hoChiMinhCity() {
  // Ba Son bridge: one leaning pylon that holds the deck with a fan of cables.
  const cables = [110, 150, 190, 230, 270, 400, 430, 460, 490].map((x, i) =>
    `M${x} 330L${378 - (i < 5 ? i : 9 - i) * 2} ${266 + (i < 5 ? i : 9 - i) * 9}`);
  return {
    far: [
      ...tower("far", 600, 262, 34), ...tower("far", 642, 246, 36, 10),
      // Landmark 81: a bundle of tubes that end at different heights
      ...[[968, 214, 18], [984, 160, 18], [1000, 112, 16], [1014, 72, 16], [1028, 104, 16],
        [1042, 146, 18], [1058, 198, 18]].map(([x, top, width]) => block("far", x, top, width, 400 - top)),
      block("far", 1020, 44, 4, 30), ...windows(984, 220, 78, 180), ...windows(1000, 118, 44, 100),
      ...[[900, 246], [932, 236], [1086, 240], [1118, 250], [1150, 238], [1176, 252]].flatMap(
        ([x, top]) => tower("far", x, top, 26),
      ),
    ],
    middle: [
      part("steel cable", cables.join("")), part("steel deck", "M0 333H560"),
      part("pylon", "M388 400Q396 320 368 256L376 253Q408 320 401 400z"),
      ...tower("middle", 668, 238, 44, 26), ...tower("middle", 720, 262, 38, -16),
      // Bitexco: a lotus bud with a helipad near the top
      part("middle", "M770 400C764 300 774 176 806 112Q812 104 816 114C832 176 838 300 834 400z"),
      ...windows(786, 190, 38, 210), part("trim", "M820 196H856L848 203H824z"),
      ...tower("middle", 850, 284, 40, 12),
      ...houses("middle", [
        [1100, 330, 30, 0], [1130, 316, 28, 0], [1158, 336, 26, 12], [1184, 322, 16, 0],
      ]).flat(),
    ],
    near: [
      part("shore", "M0 376H1200V400H0z"),
      ...tree(60, 378, 70), ...tree(150, 378, 58), ...tree(236, 378, 72), ...tree(330, 378, 56),
      ...tree(430, 378, 66), ...tree(520, 378, 60),
      // Ben Thanh market: the clock gate between two long tiled halls
      part("roof", "M560 346L590 318H850L880 346z"), block("plaster", 566, 346, 308, 32),
      ...arches(566, 378, 110, 4, 16, 14), ...arches(764, 378, 110, 4, 16, 14),
      block("plaster", 676, 318, 88, 60), block("trim", 670, 313, 100, 6),
      ...arches(676, 378, 88, 3, 18, 22), block("plaster", 694, 262, 52, 51),
      block("trim", 689, 257, 62, 6), part("roof", "M692 257L706 236H734L748 257z"),
      part("roof", "M714 236L720 222L726 236z"),
      svg("circle", { class: "clock", cx: 720, cy: 286, r: 14 }),
      part("hands", "M720 286V277M720 286L727 290"),
      ...tree(930, 378, 64), ...tree(1010, 378, 78), ...tree(1100, 378, 60), ...tree(1176, 378, 84),
    ],
  };
}

const SKYLINES = { Hanoi: hanoi, "Ho Chi Minh City": hoChiMinhCity };

function drawScene(box, city) {
  const layers = SKYLINES[city]();
  const air = (km) => svg("rect", { class: "air", width: 1200, height: 400, "data-km": km });
  box.replaceChildren(
    html("div", { class: "air", "data-km": AIR.sky }),
    svg("svg", { viewBox: "0 0 1200 400", preserveAspectRatio: "xMaxYMax slice", "aria-hidden": "true" },
      svg("defs", {}, svg("linearGradient", { id: "thinning", x2: 0, y2: 1 },
        svg("stop", { offset: 0, "stop-opacity": 0 }), svg("stop", { offset: 0.5 }))),
      ["far", "middle", "near"].map((name) => [svg("g", {}, ...layers[name].flat()), air(AIR[name])])),
  );
}

function setHaze(box, pm25) {
  for (const air of box.querySelectorAll(".air")) {
    air.style.opacity = 1 - Math.exp(-HAZE_PER_KM * pm25 * air.dataset.km);
  }
}
