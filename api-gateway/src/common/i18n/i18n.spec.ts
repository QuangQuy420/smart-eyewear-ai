import { parseLanguage } from './language';
import { messages } from './messages';
import { translate } from './translate';

const placeholders = (text: string) => (text.match(/\{\w+\}/g) ?? []).sort();

describe('message catalog', () => {
  it('has the same keys and placeholders in English and Vietnamese', () => {
    expect(Object.keys(messages.vi).sort()).toEqual(
      Object.keys(messages.en).sort(),
    );
    for (const [key, text] of Object.entries(messages.en)) {
      const vi = messages.vi[key as keyof typeof messages.vi];
      expect([key, placeholders(vi)]).toEqual([key, placeholders(text)]);
    }
  });

  it('formats numbers and lists for the language', () => {
    const params = { property: 'source', first: ['real', 'all'] };

    expect(translate('vi', 'validation.isIn', params)).toBe(
      'source chỉ được là real hoặc all',
    );
    expect(
      translate('vi', 'validation.max', { property: 'x', first: 3_600_000 }),
    ).toBe('x tối đa là 3.600.000');
  });
});

describe('parseLanguage', () => {
  it.each([
    ['vi', 'vi'],
    ['vi-VN,vi;q=0.9,en;q=0.8', 'vi'],
    ['VI;q=0.5', 'vi'],
    ['en-US,vi;q=0.9', 'en'],
    ['vietnamese', 'en'],
    ['fr', 'en'],
    ['', 'en'],
    [undefined, 'en'],
  ])('reads %p as %s', (header, language) => {
    expect(parseLanguage(header)).toBe(language);
  });
});
