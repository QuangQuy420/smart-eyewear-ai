import {
  Controller,
  Get,
  Headers,
  HttpCode,
  Logger,
  NotFoundException,
  Param,
  Post,
  Req,
  Res,
  UnauthorizedException,
} from '@nestjs/common';
import type { RawBodyRequest } from '@nestjs/common';
import type { Request, Response } from 'express';
import { localized } from '../common/i18n/translate';
import { storedReasonText } from '../common/i18n/stored-reason';
import { getLanguage } from '../common/request-context';
import { UuidPipe } from '../common/uuid.pipe';
import { SepayConfig } from '../config/sepay-config';
import { Payment } from '../db/entities/payment.entity';
import { PaymentsService, TransferInfo } from '../services/payments.service';
import {
  isValidSepaySignature,
  parseSepayTransfer,
} from '../services/sepay-webhook';
import { PaymentResponseDto } from './dto/payment-response.dto';

/**
 * SePay bank-transfer routes (reached through `api-gateway`) plus an internal/debug lookup
 * (not routed). There is no `POST /payments`: checkout goes through
 * `payment.create.requested` on `order-saga-events` (see
 * `OrderSagaEventConsumer`/`PaymentsService.processPayment`).
 */
@Controller('payments')
export class PaymentsController {
  private readonly logger = new Logger(PaymentsController.name);

  constructor(
    private readonly paymentsService: PaymentsService,
    private readonly sepayConfig: SepayConfig,
  ) {}

  /**
   * `POST /payments/sepay/webhook` — a bank transaction reported by SePay.
   * Access: HMAC signature over the raw body (`X-SePay-Signature`, `X-SePay-Timestamp`); 401
   * when it is wrong, too old, or no secret is configured. Answers exactly `{ success: true }`
   * (no envelope), which SePay requires; any other answer makes it retry.
   */
  @Post('sepay/webhook')
  async sepayWebhook(
    @Req() request: RawBodyRequest<Request>,
    @Res() response: Response,
    @Headers('x-sepay-signature') signature?: string,
    @Headers('x-sepay-timestamp') timestamp?: string,
  ): Promise<void> {
    const rawBody = request.rawBody ?? Buffer.alloc(0);
    if (
      !isValidSepaySignature(
        this.sepayConfig.webhookSecret,
        rawBody,
        signature,
        timestamp,
      )
    ) {
      throw new UnauthorizedException(localized('payment.webhookSignature'));
    }

    const transfer = parseSepayTransfer(rawBody);
    if (transfer) {
      await this.paymentsService.handleSepayTransfer(transfer);
    } else {
      // Signed but not a transfer we understand: a retry would not change that.
      this.logger.error('Ignoring a signed SePay webhook with an unknown body');
    }
    response.status(200).json({ success: true });
  }

  /**
   * `GET /payments/:orderId/users/:userId/transfer-info` — bank account, transfer content and
   * QR of a SEPAY order. Access: internal; the gateway passes the signed-in user's id.
   * 404 when the user has no SEPAY payment for that order (yet).
   */
  @Get(':orderId/users/:userId/transfer-info')
  async getTransferInfo(
    @Param('orderId', UuidPipe) orderId: string,
    @Param('userId', UuidPipe) userId: string,
  ): Promise<TransferInfo> {
    const info = await this.paymentsService.getTransferInfo(orderId, userId);
    if (!info) {
      throw new NotFoundException(localized('payment.noTransferInfo'));
    }
    return info;
  }

  /**
   * `POST /payments/:orderId/confirm-refund` — the admin sent the customer's transfer back.
   * Access: internal; the gateway checks `order:manage`. 404 when the order has no payment,
   * 409 when it is not waiting for a refund.
   */
  @Post(':orderId/confirm-refund')
  @HttpCode(200)
  async confirmRefund(
    @Param('orderId', UuidPipe) orderId: string,
  ): Promise<PaymentResponseDto> {
    return this.toDto(
      await this.paymentsService.confirmRefund(orderId),
      orderId,
    );
  }

  /**
   * `GET /payments/:orderId` — returns the payment of one order.
   * Access: no auth check; not routed by the gateway. Reads `payments`.
   * 400 when `orderId` is not a UUID. 404 when the order has no payment.
   */
  @Get(':orderId')
  async findByOrderId(
    @Param('orderId', UuidPipe) orderId: string,
  ): Promise<PaymentResponseDto> {
    return this.toDto(
      await this.paymentsService.getByOrderId(orderId),
      orderId,
    );
  }

  private toDto(payment: Payment | null, orderId: string): PaymentResponseDto {
    if (!payment) {
      throw new NotFoundException(localized('payment.notFound', { orderId }));
    }
    return {
      id: payment.id,
      orderId: payment.orderId,
      userId: payment.userId,
      orderCode: payment.orderCode,
      amount: payment.amount,
      paymentMethod: payment.paymentMethod,
      status: payment.status,
      transactionCode: payment.transactionCode,
      failureReason:
        payment.failureReason &&
        storedReasonText(payment.failureReason, getLanguage()),
      createdAt: payment.createdAt,
      updatedAt: payment.updatedAt,
    };
  }
}
