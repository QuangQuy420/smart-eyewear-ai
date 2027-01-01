import { fireEvent, screen } from "@testing-library/react";
import { getClientLocale } from "@/i18n/client-locale";
import { renderWithIntl } from "@/test/intl";
import { LanguageSwitcher } from "./LanguageSwitcher";

const refresh = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

it("defaults to English, then saves the chosen language and refreshes the page", () => {
  renderWithIntl(<LanguageSwitcher />);
  const select = screen.getByLabelText("Language");
  expect(select).toHaveValue("en");

  fireEvent.change(select, { target: { value: "vi" } });

  expect(getClientLocale()).toBe("vi");
  expect(refresh).toHaveBeenCalledTimes(1);
});
