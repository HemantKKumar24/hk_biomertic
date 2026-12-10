const CODE39_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-*";
const CODE39_VALUES = [
  0x034, 0x121, 0x061, 0x160, 0x031, 0x130, 0x070, 0x025, 0x124, 0x064,
  0x109, 0x049, 0x148, 0x019, 0x118, 0x058, 0x00d, 0x10c, 0x04c, 0x01c,
  0x103, 0x043, 0x142, 0x013, 0x112, 0x052, 0x007, 0x106, 0x046, 0x016,
  0x181, 0x0c1, 0x1c0, 0x091, 0x190, 0x0d0, 0x085, 0x094,
];
const CODE39: Record<string, number> = Object.fromEntries(
  CODE39_CHARS.split("").map((ch, idx) => [ch, CODE39_VALUES[idx]])
);

export function MemberBarcode({ code }: { code: string }) {
  let x = 10;
  const rects: Array<{ x: number; width: number }> = [];

  for (const ch of `*${code.toUpperCase()}*`) {
    const pattern = CODE39[ch];
    if (pattern === undefined) continue;
    for (let index = 0; index < 9; index++) {
      const width = pattern & (1 << (8 - index)) ? 3 : 1;
      if (index % 2 === 0) {
        rects.push({ x, width });
      }
      x += width;
    }
    x += 1;
  }

  return (
    <svg
      className="membership-barcode"
      viewBox={`0 0 ${x + 9} 54`}
      role="img"
      aria-label="Scannable member code"
      xmlns="http://www.w3.org/2000/svg"
    >
      {rects.map((bar, idx) => (
        <rect key={idx} x={bar.x} y={6} width={bar.width} height={42} />
      ))}
    </svg>
  );
}
