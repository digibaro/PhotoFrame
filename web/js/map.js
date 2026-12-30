// Placing things on the maps of the planes and the ships.

// Where a place is on the map of the whole world, in pixels. All web maps are drawn this way ("Mercator").
export function mercator([latitude, longitude], zoom) {
  const size = 256 * 2 ** zoom, angle = latitude * Math.PI / 180;
  return [
    (longitude + 180) / 360 * size,
    (1 - Math.asinh(Math.tan(angle)) / Math.PI) / 2 * size,
  ];
}

// Gives a function from [latitude, longitude] to a point on the screen. `middle`: the place in the middle of it.
export function screenPlace(middle, zoom) {
  const [middleX, middleY] = mercator(middle, zoom);
  return (place) => {
    const [x, y] = mercator(place, zoom);
    return { x: x - middleX + innerWidth / 2, y: y - middleY + innerHeight / 2 };
  };
}

export const onScreen = (edge) => ({ x, y }) =>
  x > edge && x < innerWidth - edge && y > edge && y < innerHeight - edge;
