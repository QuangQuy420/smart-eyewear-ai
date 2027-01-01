import { Injectable, ValidationError, ValidationPipe } from '@nestjs/common';
import { getMetadataStorage, ValidationArguments } from 'class-validator';
import { MessageKey, messages } from './messages';
import { MessageParam, t } from './translate';

/** `message` option of a class-validator decorator: the text in the request's language. */
export function validationText(
  key: MessageKey,
): (args: ValidationArguments) => string {
  return ({ property, constraints }) =>
    t(key, {
      property,
      // Undefined at run time for decorators without arguments, such as `IsNotEmpty`.
      first: (constraints as MessageParam[] | undefined)?.[0] as MessageParam,
    });
}

/**
 * `ValidationPipe` with messages in the request's language. Decorators without their own
 * `message` use the catalog entry `validation.<constraint name>`.
 */
@Injectable()
export class LocalizedValidationPipe extends ValidationPipe {
  protected override flattenValidationErrors(
    errors: ValidationError[],
  ): string[] {
    return super.flattenValidationErrors(errors.map(localizeError));
  }
}

function localizeError(error: ValidationError): ValidationError {
  return {
    ...error,
    constraints:
      error.constraints &&
      Object.fromEntries(
        Object.entries(error.constraints).map(([name, text]) => [
          name,
          localizeConstraint(error, name, text),
        ]),
      ),
    children: error.children?.map(localizeError),
  };
}

function localizeConstraint(
  error: ValidationError,
  name: string,
  text: string,
): string {
  const key = `validation.${name}`;
  if (!(key in messages.en)) {
    return text;
  }

  // The error itself does not say which limits were checked; the decorators' metadata does.
  const target = error.target?.constructor;
  const rule = target
    ? getMetadataStorage()
        .getTargetValidationMetadatas(target, '', true, false)
        .find(
          (metadata) =>
            metadata.propertyName === error.property &&
            (metadata.name ?? metadata.type) === name,
        )
    : undefined;
  if (rule?.message) {
    return text;
  }

  const constraints = (rule?.constraints ?? []) as MessageParam[];
  return t(key as MessageKey, {
    property: rule?.each
      ? t('validation.each', { property: error.property })
      : error.property,
    first: constraints[0],
    second: constraints[1],
  });
}
