import { BadRequestException } from '@nestjs/common';
import { LocalizedValidationPipe } from '../../common/i18n/localized-validation.pipe';
import { Language } from '../../common/i18n/language';
import { requestContext } from '../../common/request-context';
import { CreateProductDto } from './create-product.dto';

const pipe = new LocalizedValidationPipe({
  whitelist: true,
  forbidNonWhitelisted: true,
  transform: true,
  transformOptions: { enableImplicitConversion: true },
});

async function errorsOf(body: object, language: Language): Promise<string[]> {
  const error = await requestContext.run({ language }, () =>
    pipe
      .transform(body, { type: 'body', metatype: CreateProductDto })
      .catch((e: BadRequestException) => e),
  );
  return (error.getResponse() as { message: string[] }).message;
}

describe('CreateProductDto messages', () => {
  const body = {
    name: '',
    categoryId: '5f1c2d3e-0000-4000-8000-000000000001',
    brandId: 'x',
    frameShape: 'ROUND',
    genderTarget: 'MALE',
    basePrice: 1_000_000_000,
    lensWidthMm: 5,
    extra: 1,
  };

  it('are English by default', async () => {
    expect(await errorsOf(body, 'en')).toEqual([
      'property extra should not exist',
      'The product name must not be empty',
      'brandId must be a UUID',
      'The lens width must be from 40 to 65 mm',
      'The base price must not be greater than 99,999,999.99',
    ]);
  });

  it('are Vietnamese for a Vietnamese reader', async () => {
    expect(await errorsOf(body, 'vi')).toEqual([
      'Trường extra không được hỗ trợ',
      'Tên sản phẩm không được để trống',
      'brandId phải là UUID',
      'Chiều rộng tròng phải từ 40 đến 65 mm',
      'Giá gốc không được vượt quá 99.999.999,99',
    ]);
  });
});
