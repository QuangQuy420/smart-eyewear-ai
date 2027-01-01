import { screen } from "@testing-library/react";
import { getMyProfile } from "@/lib/api";
import { renderWithIntl } from "@/test/intl";
import AdminLayout from "./layout";

jest.mock("next/navigation", () => ({
  usePathname: () => "/admin/orders",
  useRouter: () => mockRouter,
}));
jest.mock("@/lib/api", () => ({ getMyProfile: jest.fn() }));
jest.mock("@/lib/auth/session", () => ({
  getAccessToken: () => "token-123",
  removeAccessToken: jest.fn(),
}));

const mockRouter = { replace: jest.fn(), refresh: jest.fn() };

beforeEach(() => {
  (getMyProfile as jest.Mock).mockResolvedValue({
    data: {
      userId: "u1",
      email: "admin@example.com",
      username: "admin",
      roles: ["ADMIN"],
      permissions: ["order:manage"],
      status: "ACTIVE",
    },
  });
});

it("shows the allowed menu entries and the language switcher in English", async () => {
  renderWithIntl(<AdminLayout>content</AdminLayout>);

  expect(await screen.findByRole("link", { name: "Orders" })).toHaveAttribute(
    "href",
    "/admin/orders",
  );
  expect(screen.getByRole("link", { name: "AI models" })).toBeInTheDocument();
  expect(screen.queryByRole("link", { name: "Products" })).not.toBeInTheDocument();
  expect(screen.getByLabelText("Language")).toHaveValue("en");
  expect(screen.getByRole("button", { name: "Log out" })).toBeInTheDocument();
});

it("shows the menu in Vietnamese", async () => {
  renderWithIntl(<AdminLayout>content</AdminLayout>, { locale: "vi" });

  expect(await screen.findByRole("link", { name: "Đơn hàng" })).toBeInTheDocument();
  expect(screen.getByRole("button", { name: "Đăng xuất" })).toBeInTheDocument();
});
