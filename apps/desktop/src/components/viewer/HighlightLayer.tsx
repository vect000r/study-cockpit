interface Props {
  boxes: number[][];
  scale: number;
}

export default function HighlightLayer({ boxes, scale }: Props) {
  return (
    <div className="highlight-layer" aria-hidden="true">
      {boxes.map(([left, top, right, bottom], index) => (
        <div
          key={index}
          className="highlight-box"
          style={{
            position: "absolute",
            left: left * scale,
            top: top * scale,
            width: (right - left) * scale,
            height: (bottom - top) * scale,
          }}
        />
      ))}
    </div>
  );
}
