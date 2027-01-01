import { BadRequestException } from '@nestjs/common';
import { RequiredFilePipe } from './file-upload';

describe('RequiredFilePipe', () => {
  it('rejects an upload without a file part with 400 ', async () => {
    const result = RequiredFilePipe.transform(undefined);

    await expect(result).rejects.toBeInstanceOf(BadRequestException);
    await expect(result).rejects.toThrow('The file to upload is missing (field "file")');
  });
});
