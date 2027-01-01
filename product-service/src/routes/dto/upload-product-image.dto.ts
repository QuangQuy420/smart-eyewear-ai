import { IsEnum, IsOptional, IsUUID } from 'class-validator';
import { ImageKind } from '../../db/enums/image-kind.enum';
import { validationText } from '../../common/i18n/localized-validation.pipe';

export class UploadProductImageDto {
  @IsOptional()
  @IsUUID()
  variantId?: string;

  @IsOptional()
  @IsEnum(ImageKind, { message: validationText('image.kind') })
  kind?: ImageKind;
}
