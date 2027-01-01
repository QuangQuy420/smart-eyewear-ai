import { screen } from "@testing-library/react";
import { renderWithIntl } from "@/test/intl";
import { Footer } from "./Footer";

describe("Footer", () => {
  it("renders the face-photo trust note", () => {
    renderWithIntl(<Footer />);

    expect(
      screen.getByText(/your face photos are never stored/i),
    ).toBeInTheDocument();
  });

  it("still shows a copyright line", () => {
    renderWithIntl(<Footer />);

    expect(screen.getByText(/©.*smart eyewear/i)).toBeInTheDocument();
  });
});
