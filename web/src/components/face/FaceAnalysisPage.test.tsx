import { fireEvent, screen, waitFor } from "@testing-library/react";
import { analyzeFace, getFaceAnalysisHistory } from "@/lib/api";
import { saveAccessToken } from "@/lib/auth/session";
import { renderWithIntl } from "@/test/intl";
import { FaceAnalysisPage } from "./FaceAnalysisPage";

jest.mock("next/navigation", () => ({ useRouter: () => ({ replace: jest.fn() }) }));
jest.mock("@/hooks/useStaticFaceOverlay", () => ({
  useStaticFaceOverlay: () => ({ status: "idle", errorMessage: null }),
}));
jest.mock("./FaceCameraCapture", () => ({ FaceCameraCapture: () => null }));
jest.mock("@/lib/api", () => ({
  ...jest.requireActual("@/lib/api"),
  analyzeFace: jest.fn(),
  getFaceAnalysisHistory: jest.fn(),
}));

const mockedAnalyzeFace = analyzeFace as jest.Mock;

async function dropFile(file: File) {
  fireEvent.drop(await screen.findByText("Drop a portrait photo here, or press Choose file"), {
    dataTransfer: { files: [file] },
  });
}

describe("FaceAnalysisPage", () => {
  beforeEach(() => {
    saveAccessToken("token");
    URL.createObjectURL = jest.fn(() => "blob:photo");
    URL.revokeObjectURL = jest.fn();
    (getFaceAnalysisHistory as jest.Mock).mockResolvedValue({ data: [], meta: { totalPages: 1 } });
    // Stays on the loading state.
    mockedAnalyzeFace.mockReset().mockReturnValue(new Promise(() => {}));
  });

  it("analyzes a dropped photo", async () => {
    renderWithIntl(<FaceAnalysisPage />);
    const photo = new File(["x"], "me.png", { type: "image/png" });

    await dropFile(photo);

    await waitFor(() => expect(mockedAnalyzeFace).toHaveBeenCalledWith(photo, "token"));
    expect(screen.getByText("me.png")).toBeInTheDocument();
  });

  it("refuses a dropped file that is not a photo", async () => {
    renderWithIntl(<FaceAnalysisPage />);

    await dropFile(new File(["x"], "cv.pdf", { type: "application/pdf" }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Use a JPG, PNG or WebP photo.");
    expect(mockedAnalyzeFace).not.toHaveBeenCalled();
  });
});
