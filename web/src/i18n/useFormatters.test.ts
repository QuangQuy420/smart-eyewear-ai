import { createFormatters } from "./useFormatters";

describe("usd", () => {
  it("keeps enough decimals for the cost of one AI call", () => {
    const { usd } = createFormatters("en");
    expect(usd(0)).toBe("$0.00");
    expect(usd(0.02)).toBe("$0.02");
    expect(usd(0.0004)).toBe("$0.0004");
    expect(usd(0.00039)).toBe("$0.00039");
    expect(usd(0.1234)).toBe("$0.12");
    expect(usd(12.345)).toBe("$12.35");
  });

  it("uses the Vietnamese number format", () => {
    expect(createFormatters("vi").usd(0.0004)).toMatch(/^0,0004\s/);
  });
});
