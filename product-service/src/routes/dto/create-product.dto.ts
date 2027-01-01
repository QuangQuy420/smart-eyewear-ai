import {
  ArrayUnique,
  IsArray,
  IsEnum,
  IsInt,
  IsNotEmpty,
  IsNumber,
  IsOptional,
  IsPositive,
  IsString,
  IsUUID,
  Max,
  MaxLength,
  Min,
} from 'class-validator';
import { FrameShape } from '../../db/enums/frame-shape.enum';
import { GenderTarget } from '../../db/enums/gender-target.enum';
import { ProductStatus } from '../../db/enums/product-status.enum';
import { FaceShape } from '../../db/enums/face-shape.enum';
import { MaterialType } from '../../db/enums/material-type.enum';
import { validationText } from '../../common/i18n/localized-validation.pipe';

/** Upper bound of `ps_products.base_price` / `ps_product_variants.extra_price` (numeric(10,2)). */
export const MAX_PRICE = 99_999_999.99;

export class CreateProductDto {
  @IsString()
  @IsNotEmpty({ message: validationText('product.nameEmpty') })
  @MaxLength(255)
  name: string;

  @IsUUID()
  categoryId: string;

  @IsUUID()
  brandId: string;

  @IsEnum(FrameShape)
  frameShape: FrameShape;

  @IsEnum(GenderTarget)
  genderTarget: GenderTarget;

  @IsOptional()
  @IsString()
  @MaxLength(100)
  material?: string | null;

  @IsOptional()
  @IsEnum(MaterialType, { message: validationText('product.materialType') })
  materialType?: MaterialType | null;

  /** Frame measurements in mm — whole numbers. */
  @IsOptional()
  @IsInt({ message: validationText('product.lensWidthInteger') })
  @Min(40, { message: validationText('product.lensWidthRange') })
  @Max(65, { message: validationText('product.lensWidthRange') })
  lensWidthMm?: number | null;

  @IsOptional()
  @IsInt({ message: validationText('product.bridgeWidthInteger') })
  @Min(12, { message: validationText('product.bridgeWidthRange') })
  @Max(26, { message: validationText('product.bridgeWidthRange') })
  bridgeWidthMm?: number | null;

  @IsOptional()
  @IsInt({ message: validationText('product.templeLengthInteger') })
  @Min(120, { message: validationText('product.templeLengthRange') })
  @Max(160, { message: validationText('product.templeLengthRange') })
  templeLengthMm?: number | null;

  @IsOptional()
  @IsInt({ message: validationText('product.frameWidthInteger') })
  @Min(110, { message: validationText('product.frameWidthRange') })
  @Max(160, { message: validationText('product.frameWidthRange') })
  frameWidthMm?: number | null;

  @IsNumber()
  @IsPositive()
  @Max(MAX_PRICE, { message: validationText('product.basePriceMax') })
  basePrice: number;

  /** English text; also shown to Vietnamese readers when `descriptionVi` is empty. */
  @IsOptional()
  @IsString()
  description?: string | null;

  /** Vietnamese text. */
  @IsOptional()
  @IsString()
  descriptionVi?: string | null;

  @IsOptional()
  @IsString()
  faceFitNote?: string | null;

  @IsOptional()
  @IsArray()
  @ArrayUnique()
  @IsEnum(FaceShape, { each: true })
  faceShapes?: FaceShape[];

  /** Optional — service defaults to PUBLISHED on create if omitted (not the entity's DRAFT default). */
  @IsOptional()
  @IsEnum(ProductStatus)
  status?: ProductStatus;
}
