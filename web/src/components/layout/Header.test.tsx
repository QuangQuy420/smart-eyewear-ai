import { screen } from "@testing-library/react";
import { usePathname, useRouter } from "next/navigation";
import { renderWithIntl } from "@/test/intl";
import { Header } from "./Header";

jest.mock("next/navigation", () => ({
  useRouter: jest.fn(),
  usePathname: jest.fn(),
}));

const mockedUseRouter = useRouter as jest.Mock;
const mockedUsePathname = usePathname as jest.Mock;

describe("Header", () => {
  beforeEach(() => {
    mockedUseRouter.mockReturnValue({ push: jest.fn(), refresh: jest.fn() });
    mockedUsePathname.mockReturnValue("/");
  });

  afterEach(() => {
    jest.clearAllMocks();
  });

  it("links the logo to the homepage", () => {
    renderWithIntl(<Header />);

    expect(screen.getByRole("link", { name: /smart eyewear/i })).toHaveAttribute("href", "/");
  });

  it("links to the products, the face analysis and the login page", () => {
    renderWithIntl(<Header />);

    expect(screen.getByRole("link", { name: "Products" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Face analysis" })).toHaveAttribute(
      "href",
      "/face-analysis",
    );
    expect(screen.getByRole("link", { name: "Log in" })).toHaveAttribute("href", "/login");
  });

  it("links the cart icon to the cart page", () => {
    renderWithIntl(<Header />);

    expect(screen.getByRole("link", { name: "Cart" })).toHaveAttribute("href", "/cart");
  });

  it("has its links in Vietnamese and a language switcher", () => {
    renderWithIntl(<Header />, { locale: "vi" });

    expect(screen.getByRole("link", { name: "Sản phẩm" })).toHaveAttribute("href", "/");
    expect(screen.getByRole("link", { name: "Đăng nhập" })).toHaveAttribute("href", "/login");
    expect(screen.getByRole("combobox", { name: "Ngôn ngữ" })).toHaveValue("vi");
  });
});
