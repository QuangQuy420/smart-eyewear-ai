import { ArgumentMetadata, BadRequestException } from '@nestjs/common';
import { LocalizedValidationPipe } from '../../common/i18n/localized-validation.pipe';
import { ActivateModelDto } from './activate-model.dto';

/** Same pipe options as the PUT body pipe in `admin-analytics.controller.ts`. */
describe('ActivateModelDto', () => {
  const pipe = new LocalizedValidationPipe({ whitelist: true, forbidNonWhitelisted: true });
  const meta: ArgumentMetadata = { type: 'body', metatype: ActivateModelDto, data: '' };

  it('accepts a valid model version', async () => {
    await expect(
      pipe.transform({ version: 'v2-full-real-20261005-svm' }, meta),
    ).resolves.toEqual({ version: 'v2-full-real-20261005-svm' });
  });

  it('rejects a malformed version such as `..` with 400', async () => {
    await expect(pipe.transform({ version: '..' }, meta)).rejects.toBeInstanceOf(
      BadRequestException,
    );
  });
});
