import { Type } from 'class-transformer';
import {
  ArrayMaxSize,
  ArrayMinSize,
  IsArray,
  IsIn,
  IsInt,
  IsISO8601,
  IsOptional,
  IsString,
  IsUUID,
  Max,
  MaxLength,
  Min,
  ValidateNested,
} from 'class-validator';
import { validationText } from '../../common/i18n/localized-validation.pipe';

export const CLIENT_BEHAVIOR_EVENT_TYPES = ['VIEW', 'TRY_ON'] as const;
export type ClientBehaviorEventType =
  (typeof CLIENT_BEHAVIOR_EVENT_TYPES)[number];

const FACE_SHAPES = ['ROUND', 'SQUARE', 'OVAL', 'HEART', 'DIAMOND', 'OBLONG'];

/** Optional details for one event; unknown keys are stripped by the pipe. */
export class TrackEventContextDto {
  @IsOptional()
  @IsString()
  @MaxLength(64)
  sessionId?: string;

  @IsOptional()
  @IsInt()
  @Min(0, { message: validationText('field.durationNegative') })
  @Max(3_600_000, { message: validationText('field.durationMax') })
  durationMs?: number;

  @IsOptional()
  @IsIn(FACE_SHAPES, { message: validationText('field.faceShape') })
  faceShape?: string;

  @IsOptional()
  @IsUUID()
  variantId?: string;
}

/**
 * One client-side behavior event. Only VIEW / TRY_ON are accepted from the
 * browser — LIKE / ADD_TO_CART / PURCHASE are published by the services.
 * `userId` is never read from the body (it comes from the JWT).
 */
export class TrackEventDto {
  @IsUUID('4', { message: validationText('field.uuidV4') })
  eventId: string;

  @IsIn(CLIENT_BEHAVIOR_EVENT_TYPES)
  eventType: ClientBehaviorEventType;

  @IsUUID()
  productId: string;

  @IsISO8601({ strict: true })
  occurredAt: string;

  @IsOptional()
  @ValidateNested()
  @Type(() => TrackEventContextDto)
  context?: TrackEventContextDto;
}

/** Body for `POST /api/events` — a batch of 1–20 events. */
export class TrackEventsDto {
  @IsArray()
  @ArrayMinSize(1, { message: validationText('field.eventsMin') })
  @ArrayMaxSize(20, { message: validationText('field.eventsMax') })
  @ValidateNested({ each: true })
  @Type(() => TrackEventDto)
  events: TrackEventDto[];
}
