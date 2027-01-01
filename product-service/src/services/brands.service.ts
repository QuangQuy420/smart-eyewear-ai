import {
  ConflictException,
  Inject,
  Injectable,
  NotFoundException,
} from '@nestjs/common';
import { QueryFailedError } from 'typeorm';
import { Brand } from '../db/entities/brand.entity';
import { IBrandRepository } from '../repositories/brand.repository';
import { BRAND_REPOSITORY } from '../repositories/tokens';
import { CreateBrandDto } from '../routes/dto/create-brand.dto';
import { BrandResponseDto } from '../routes/dto/brand-response.dto';
import { UpdateBrandDto } from '../routes/dto/update-brand.dto';
import { PaginationQueryDto } from '../routes/dto/pagination-query.dto';
import { Paginated, paginated } from '../common/api-response';
import { localized } from '../common/i18n/translate';

@Injectable()
export class BrandsService {
  constructor(
    @Inject(BRAND_REPOSITORY)
    private readonly brandRepository: IBrandRepository,
  ) {}

  async findAll(
    query: PaginationQueryDto,
  ): Promise<Paginated<BrandResponseDto>> {
    const { items, total } = await this.brandRepository.findPage(
      query.page,
      query.limit,
    );
    return paginated(
      items.map((brand) => this.toResponseDto(brand)),
      total,
      query.page,
      query.limit,
    );
  }

  async findOne(id: string): Promise<BrandResponseDto> {
    const brand = await this.brandRepository.findById(id);
    if (!brand) {
      throw new NotFoundException(localized('brand.notFound'));
    }
    return this.toResponseDto(brand);
  }

  async create(dto: CreateBrandDto): Promise<BrandResponseDto> {
    const name = dto.name.trim();
    await this.assertNameAvailable(name);

    try {
      const brand = await this.brandRepository.create({
        name,
        logoUrl: dto.logoUrl ?? null,
        description: dto.description ?? null,
      });
      return this.toResponseDto(brand);
    } catch (error) {
      if (this.isUniqueViolation(error)) {
        throw new ConflictException(localized('brand.nameTaken'));
      }
      throw error;
    }
  }

  async update(id: string, dto: UpdateBrandDto): Promise<BrandResponseDto> {
    const existing = await this.brandRepository.findById(id);
    if (!existing) {
      throw new NotFoundException(localized('brand.notFound'));
    }

    const name = dto.name?.trim();
    if (name !== undefined) {
      await this.assertNameAvailable(name, id);
    }

    try {
      const brand = await this.brandRepository.update(id, {
        ...(name !== undefined ? { name } : {}),
        ...(dto.logoUrl !== undefined ? { logoUrl: dto.logoUrl } : {}),
        ...(dto.description !== undefined
          ? { description: dto.description }
          : {}),
      });
      if (!brand) {
        throw new NotFoundException(localized('brand.notFound'));
      }
      return this.toResponseDto(brand);
    } catch (error) {
      if (this.isUniqueViolation(error)) {
        throw new ConflictException(localized('brand.nameTaken'));
      }
      throw error;
    }
  }

  async remove(id: string): Promise<void> {
    const brand = await this.brandRepository.findById(id);
    if (!brand) {
      throw new NotFoundException(localized('brand.notFound'));
    }

    if (await this.brandRepository.countProducts(id)) {
      throw new ConflictException(localized('brand.inUse'));
    }

    try {
      await this.brandRepository.delete(id);
    } catch (error) {
      if (this.isForeignKeyViolation(error)) {
        throw new ConflictException(localized('brand.inUse'));
      }
      throw error;
    }
  }

  private async assertNameAvailable(name: string, id?: string): Promise<void> {
    const existing = await this.brandRepository.findByNameKey(
      this.toNameKey(name),
    );
    if (existing && existing.id !== id) {
      throw new ConflictException(localized('brand.nameTaken'));
    }
  }

  private toNameKey(name: string): string {
    return name.trim().toLowerCase();
  }

  private isUniqueViolation(error: unknown): boolean {
    return this.getDatabaseErrorCode(error) === '23505';
  }

  private isForeignKeyViolation(error: unknown): boolean {
    return this.getDatabaseErrorCode(error) === '23503';
  }

  private getDatabaseErrorCode(error: unknown): string | undefined {
    if (!(error instanceof QueryFailedError)) return undefined;
    return (error.driverError as { code?: string }).code;
  }

  private toResponseDto(brand: Brand): BrandResponseDto {
    return {
      id: brand.id,
      name: brand.name,
      logoUrl: brand.logoUrl,
      description: brand.description,
    };
  }
}
