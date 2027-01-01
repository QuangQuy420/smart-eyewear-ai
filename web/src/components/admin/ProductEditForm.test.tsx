import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { getBrands, getCategories, updateProduct } from "@/lib/api";
import type { Locale } from "@/i18n/config";
import { renderWithIntl } from "@/test/intl";
import type { Product } from "@/types/product";
import { ProductEditForm } from "./ProductEditForm";

const push = jest.fn();
jest.mock("next/navigation", () => ({ useRouter: () => ({ push, replace: jest.fn() }) }));
jest.mock("@/lib/api", () => ({
  createProduct: jest.fn(),
  getBrands: jest.fn(),
  getCategories: jest.fn(),
  updateProduct: jest.fn(),
  ApiError: jest.requireActual("@/lib/api/client").ApiError,
}));
jest.mock("@/lib/auth/session", () => ({ getAccessToken: () => "token-123" }));

const mockedUpdate = updateProduct as jest.Mock;
const category = { id: "c1", name: "Sunglasses", slug: "sunglasses" };
const brand = { id: "b1", name: "Ray-Ban", logoUrl: null };

const product: Product = {
  id: "p1",
  sku: "SKU-1",
  name: "Aviator Classic",
  slug: "aviator-classic",
  description: "A classic frame.",
  descriptionVi: "Gọng kính cổ điển.",
  faceFitNote: null,
  frameShape: "AVIATOR",
  genderTarget: "UNISEX",
  material: "Metal",
  materialType: "METAL",
  basePrice: 1890000,
  status: "PUBLISHED",
  brand,
  category,
  variants: [],
  images: [],
  faceShapes: [],
};

async function renderForm(locale: Locale) {
  (getCategories as jest.Mock).mockResolvedValue({ data: [category] });
  (getBrands as jest.Mock).mockResolvedValue({ data: [brand] });
  await act(async () => {
    renderWithIntl(<ProductEditForm product={product} />, { locale });
  });
}

afterEach(() => jest.clearAllMocks());

it("saves the English and Vietnamese descriptions, and null when the second is cleared", async () => {
  mockedUpdate.mockResolvedValue(product);
  await renderForm("en");

  expect(screen.getByLabelText("Description (English)")).toHaveValue("A classic frame.");
  const vietnamese = screen.getByLabelText("Description (Vietnamese)");
  expect(vietnamese).toHaveValue("Gọng kính cổ điển.");

  fireEvent.change(vietnamese, { target: { value: "Gọng phi công." } });
  fireEvent.click(screen.getByRole("button", { name: "Save product" }));
  await waitFor(() => expect(push).toHaveBeenCalledWith("/admin/products"));
  expect(mockedUpdate).toHaveBeenLastCalledWith(
    "p1",
    expect.objectContaining({
      description: "A classic frame.",
      descriptionVi: "Gọng phi công.",
    }),
    "token-123",
  );

  fireEvent.change(vietnamese, { target: { value: " " } });
  fireEvent.click(screen.getByRole("button", { name: "Save product" }));
  await waitFor(() => expect(mockedUpdate).toHaveBeenCalledTimes(2));
  expect(mockedUpdate.mock.calls[1][1].descriptionVi).toBeNull();
});

it("shows translated options but keeps the stored values in Vietnamese", async () => {
  await renderForm("vi");

  expect(screen.getByRole("option", { name: "Kính mát" })).toHaveValue("c1");
  expect(screen.getByLabelText("Loại chất liệu")).toHaveDisplayValue("Kim loại");
  expect(screen.getByLabelText("Chất liệu")).toHaveValue("Metal");

  fireEvent.change(screen.getByLabelText("Rộng tròng (40–65)"), { target: { value: "10" } });
  fireEvent.submit(document.getElementById("product-edit-form")!);
  expect(screen.getByText("Rộng tròng phải là số nguyên từ 40 đến 65 mm.")).toBeInTheDocument();
  expect(mockedUpdate).not.toHaveBeenCalled();
});
