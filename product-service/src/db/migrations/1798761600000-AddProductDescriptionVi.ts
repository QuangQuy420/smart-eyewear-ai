import { MigrationInterface, QueryRunner } from 'typeorm';

export class AddProductDescriptionVi1798761600000 implements MigrationInterface {
  name = 'AddProductDescriptionVi1798761600000';

  public async up(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(
      `ALTER TABLE "ps_products" ADD "description_vi" text`,
    );
  }

  public async down(queryRunner: QueryRunner): Promise<void> {
    await queryRunner.query(
      `ALTER TABLE "ps_products" DROP COLUMN "description_vi"`,
    );
  }
}
