import React from 'react';

interface HatchSwatchProps {
  roomType: string;
  onSheet?: boolean;
}

export function getHatchClass(roomType: string, onCell = false): string {
  const norm = roomType.trim().toLowerCase();
  if (norm === 'drawing') return onCell ? 'hatch-cell-drawing' : 'hatch-drawing';
  if (norm === 'workshop') return onCell ? 'hatch-cell-workshop' : 'hatch-workshop';
  if (norm === 'computer') return onCell ? 'hatch-cell-computer' : 'hatch-computer';
  return '';
}

export function HatchSwatch({ roomType, onSheet = false }: HatchSwatchProps) {
  const cls = getHatchClass(roomType, onSheet);
  return (
    <span
      aria-hidden="true"
      className={`${onSheet ? 'hatch-swatch-sheet' : 'hatch-swatch'} ${cls}`}
    />
  );
}
