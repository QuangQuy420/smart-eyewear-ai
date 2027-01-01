import { IsString, Matches } from 'class-validator';
import { validationText } from '../../common/i18n/localized-validation.pipe';
import { MODEL_VERSION_PATTERN } from '../../common/pattern.pipe';

/**
 * Body for `PUT /api/admin/ai/{face-shape,preference}-models/active`. The
 * upstream service checks that the version exists and loads (the source of
 * truth); this only rejects a malformed name at the gateway edge.
 */
export class ActivateModelDto {
  @IsString()
  @Matches(MODEL_VERSION_PATTERN, {
    message: validationText('field.modelVersion'),
  })
  version: string;
}
