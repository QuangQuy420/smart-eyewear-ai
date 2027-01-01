import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRouter } from "next/navigation";
import { login } from "@/lib/api";
import { renderWithIntl } from "@/test/intl";
import { LoginForm } from "./LoginForm";

jest.mock("next/navigation", () => ({
  useRouter: jest.fn(),
  useSearchParams: () => new URLSearchParams(),
}));
jest.mock("@/lib/api", () => ({
  login: jest.fn(),
  ApiError: jest.requireActual("@/lib/api/client").ApiError,
}));

const mockedUseRouter = useRouter as jest.Mock;
const mockedLogin = login as jest.Mock;

describe("LoginForm", () => {
  const push = jest.fn();
  const refresh = jest.fn();

  beforeEach(() => {
    mockedUseRouter.mockReturnValue({ push, refresh });
  });

  afterEach(() => {
    jest.clearAllMocks();
  });

  it("shows validation errors instead of submitting when fields are invalid", async () => {
    const user = userEvent.setup();
    renderWithIntl(<LoginForm />);

    await user.type(screen.getByLabelText("Email or username"), " ");
    await user.type(screen.getByLabelText(/^Password/), "short");
    await user.click(screen.getByRole("button", { name: "Log in" }));

    expect(screen.getByText("Enter your email or username.")).toBeInTheDocument();
    expect(screen.getByText("The password must have at least 8 characters.")).toBeInTheDocument();
    expect(mockedLogin).not.toHaveBeenCalled();
  });

  it("submits valid credentials and redirects on success", async () => {
    mockedLogin.mockResolvedValue({ data: { accessToken: "t" } });
    const user = userEvent.setup();
    renderWithIntl(<LoginForm />);

    await user.type(screen.getByLabelText("Email or username"), "jane@example.com");
    await user.type(screen.getByLabelText(/^Password/), "hunter22");
    await user.click(screen.getByRole("button", { name: "Log in" }));

    expect(mockedLogin).toHaveBeenCalledWith({ identifier: "jane@example.com", password: "hunter22" });
    await screen.findByRole("button", { name: "Log in" });
    expect(push).toHaveBeenCalledWith("/");
    expect(refresh).toHaveBeenCalled();
  });

  it("shows the error message when the auth call rejects", async () => {
    mockedLogin.mockRejectedValue(new (jest.requireActual("@/lib/api/client").ApiError)("Invalid credentials", 401));
    const user = userEvent.setup();
    renderWithIntl(<LoginForm />);

    await user.type(screen.getByLabelText("Email or username"), "jane@example.com");
    await user.type(screen.getByLabelText(/^Password/), "hunter22");
    await user.click(screen.getByRole("button", { name: "Log in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid credentials");
    expect(push).not.toHaveBeenCalled();
  });

  it("shows its labels and validation errors in Vietnamese", async () => {
    const user = userEvent.setup();
    renderWithIntl(<LoginForm />, { locale: "vi" });

    await user.type(screen.getByLabelText("Email hoặc tên đăng nhập"), "jane");
    await user.type(screen.getByLabelText(/^Mật khẩu/), "short");
    await user.click(screen.getByRole("button", { name: "Đăng nhập" }));

    expect(screen.getByText("Mật khẩu phải có ít nhất 8 ký tự.")).toBeInTheDocument();
  });
});
