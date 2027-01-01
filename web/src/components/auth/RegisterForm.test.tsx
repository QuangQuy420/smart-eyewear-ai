import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useRouter } from "next/navigation";
import { register } from "@/lib/api";
import { renderWithIntl } from "@/test/intl";
import { RegisterForm } from "./RegisterForm";

jest.mock("next/navigation", () => ({
  useRouter: jest.fn(),
}));
jest.mock("@/lib/api", () => ({
  register: jest.fn(),
  ApiError: jest.requireActual("@/lib/api/client").ApiError,
}));

const mockedUseRouter = useRouter as jest.Mock;
const mockedRegister = register as jest.Mock;

async function fillValidForm(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Username"), "jane");
  await user.type(screen.getByLabelText("Full name"), "Jane Doe");
  await user.type(screen.getByLabelText("Email"), "jane@example.com");
  await user.type(screen.getByLabelText("Password"), "hunter22");
  await user.type(screen.getByLabelText("Confirm password"), "hunter22");
}

describe("RegisterForm", () => {
  beforeEach(() => {
    mockedUseRouter.mockReturnValue({ push: jest.fn(), refresh: jest.fn() });
  });

  afterEach(() => {
    jest.clearAllMocks();
  });

  it("shows a validation error when the password confirmation doesn't match", async () => {
    const user = userEvent.setup();
    renderWithIntl(<RegisterForm />);

    await fillValidForm(user);
    await user.clear(screen.getByLabelText("Confirm password"));
    await user.type(screen.getByLabelText("Confirm password"), "different");
    await user.click(screen.getByRole("button", { name: "Sign up" }));

    expect(screen.getByText("The passwords do not match.")).toBeInTheDocument();
    expect(mockedRegister).not.toHaveBeenCalled();
  });

  it("submits valid input to the auth client and shows the success message", async () => {
    mockedRegister.mockResolvedValue({ data: {} });
    const user = userEvent.setup();
    renderWithIntl(<RegisterForm />);

    await fillValidForm(user);
    await user.click(screen.getByRole("button", { name: "Sign up" }));

    expect(mockedRegister).toHaveBeenCalledWith({
      username: "jane",
      fullName: "Jane Doe",
      email: "jane@example.com",
      phone: undefined,
      password: "hunter22",
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Your account is ready. Taking you to the log in page...");
  });
});
