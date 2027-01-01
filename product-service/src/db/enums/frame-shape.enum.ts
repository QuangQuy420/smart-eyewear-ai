/**
 * Frame shape taxonomy — used by `Product.frameShape`. Normalized so
 * `recommendation-service` can reuse this value directly.
 *
 * NOT the same taxonomy as `FaceShape` — do not conflate the two.
 */
export enum FrameShape {
  ROUND = 'ROUND',
  SQUARE = 'SQUARE',
  OVAL = 'OVAL',
  CAT_EYE = 'CAT_EYE',
  AVIATOR = 'AVIATOR',
  RECTANGLE = 'RECTANGLE',
  WAYFARER = 'WAYFARER',
  RIMLESS = 'RIMLESS',
}
