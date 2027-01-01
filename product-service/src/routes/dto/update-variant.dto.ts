import {
  IntersectionType,
  OmitType,
  PartialType,
  PickType,
} from '@nestjs/mapped-types';
import { IsInt, IsNumber, Max, Min, ValidateIf } from 'class-validator';
import { CreateVariantDto, MAX_STOCK } from './create-variant.dto';
import { MAX_PRICE } from './create-product.dto';
import { validationText } from '../../common/i18n/localized-validation.pipe';

/** NOT NULL columns that are required on create: may be omitted on update, never null. */
const REQUIRED_FIELDS = ['color', 'size'] as const;

/**
 * Same reason as `UpdateProductDto`: NOT NULL fields may be omitted but never null;
 * `colorHex` (nullable) keeps accepting `null`.
 */
export class UpdateVariantDto extends IntersectionType(
  PartialType(PickType(CreateVariantDto, REQUIRED_FIELDS), {
    skipNullProperties: false,
  }),
  PartialType(
    OmitType(CreateVariantDto, [
      ...REQUIRED_FIELDS,
      'extraPrice',
      'stock',
    ] as const),
  ),
) {
  // Optional on create too (so `@IsOptional()` there), but NOT NULL — declared here instead.
  @ValidateIf((_object: unknown, value: unknown) => value !== undefined)
  @IsNumber()
  @Min(0)
  @Max(MAX_PRICE, { message: validationText('variant.extraPriceMax') })
  extraPrice?: number;

  /** New *available* stock — the server keeps held reservations on top. */
  @ValidateIf((_object: unknown, value: unknown) => value !== undefined)
  @IsInt()
  @Min(0)
  @Max(MAX_STOCK, { message: validationText('variant.stockMax') })
  stock?: number;
}
