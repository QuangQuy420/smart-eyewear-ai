import { fireEvent, screen } from "@testing-library/react";
import { useProductBySlug } from "@/hooks/useProduct";
import { renderWithIntl } from "@/test/intl";
import type { Product } from "@/types/product";
import { ProductDetailPage } from "./ProductDetailPage";

jest.mock("@/hooks/useProduct", () => ({ useProductBySlug: jest.fn() }));
// The wishlist button and the reviews block call the wishlist/review APIs (and useRouter).
jest.mock("@/hooks/useWishlist", () => ({
  useWishlist: () => ({ isLiked: () => false, toggle: jest.fn() }),
}));
jest.mock("@/components/reviews/ProductReviews", () => ({ ProductReviews: () => null }));

const mockedUseProduct = useProductBySlug as jest.Mock;

const sampleProduct: Product = {
  id: "p1",
  sku: "SKU-1",
  name: "Aviator Classic",
  slug: "aviator-classic",
  description: "A timeless aviator frame.",
  faceFitNote: null,
  faceShapes: [],
  frameShape: "AVIATOR",
  genderTarget: "UNISEX",
  material: "Metal",
  materialType: "TITANIUM",
  basePrice: 1_290_000,
  status: "PUBLISHED",
  brand: { id: "b1", name: "RayShade", logoUrl: null },
  category: { id: "c1", name: "Sunglasses", slug: "sunglasses" },
  variants: [
    { id: "v1", color: "Gold", colorHex: null, size: "M", extraPrice: 0, skuVariant: "SKU-1-GOLD-M" },
  ],
  images: [{ id: "img1", imageUrl: "/img.jpg", isThumbnail: true, sortOrder: 0, variantId: null, kind: "GALLERY" }],
};

describe("ProductDetailPage", () => {
  afterEach(() => {
    jest.clearAllMocks();
  });

  it("shows a loading indicator while the product is being fetched", () => {
    mockedUseProduct.mockReturnValue({ product: null, isLoading: true, error: null });

    renderWithIntl(<ProductDetailPage slug="p1" />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading the product...");
  });

  it("shows an error message when the fetch fails", () => {
    mockedUseProduct.mockReturnValue({
      product: null,
      isLoading: false,
      error: "Product not found",
    });

    renderWithIntl(<ProductDetailPage slug="missing" />);

    expect(screen.getByRole("alert")).toHaveTextContent("Product not found");
  });

  it("renders the product's name, price, a color swatch and its main image once loaded", () => {
    mockedUseProduct.mockReturnValue({ product: sampleProduct, isLoading: false, error: null });

    renderWithIntl(<ProductDetailPage slug="p1" />);

    expect(screen.getByRole("heading", { name: "Aviator Classic" })).toBeInTheDocument();
    expect(screen.getByText("₫1,290,000")).toBeInTheDocument();
    expect(screen.getByText("Titanium")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Gold" })).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Aviator Classic" })).toHaveAttribute("src", "/img.jpg");
  });

  it("renders an explicit message when the product has no variants or images", () => {
    mockedUseProduct.mockReturnValue({
      product: { ...sampleProduct, variants: [], images: [] },
      isLoading: false,
      error: null,
    });

    renderWithIntl(<ProductDetailPage slug="p1" />);

    expect(screen.getByText("No images yet.")).toBeInTheDocument();
    expect(screen.getByText("No colors available yet.")).toBeInTheDocument();
  });

  it("renders one swatch per distinct variant color, with a text fallback for unmapped names", () => {
    mockedUseProduct.mockReturnValue({
      product: {
        ...sampleProduct,
        variants: [
          { id: "v1", color: "Gold", colorHex: null, size: "M", extraPrice: 0, skuVariant: "SKU-1-GOLD-M" },
          { id: "v2", color: "Gold", size: "L", extraPrice: 0, skuVariant: "SKU-1-GOLD-L" },
          {
            id: "v3",
            color: "Rose Quartz",
            size: "M",
            extraPrice: 0,
            skuVariant: "SKU-1-ROSE-M",
          },
        ],
      },
      isLoading: false,
      error: null,
    });

    renderWithIntl(<ProductDetailPage slug="p1" />);

    // Two variants share the "Gold" color, so only one swatch renders for it (deduplicated).
    expect(screen.getAllByRole("button", { name: "Gold" })).toHaveLength(1);
    // "Rose Quartz" isn't in the known-color lookup, so it gets a visible text label too, not
    // just a colored circle with no accessible name.
    expect(screen.getByRole("button", { name: "Rose Quartz" })).toBeInTheDocument();
    expect(screen.getByText("Rose Quartz")).toBeInTheDocument();
  });

  it("shows the Vietnamese description and labels in Vietnamese", () => {
    mockedUseProduct.mockReturnValue({
      product: { ...sampleProduct, descriptionVi: "Gọng phi công cổ điển." },
      isLoading: false,
      error: null,
    });

    renderWithIntl(<ProductDetailPage slug="p1" />, { locale: "vi" });

    expect(screen.getByText("Gọng phi công cổ điển.")).toBeInTheDocument();
    expect(screen.queryByText("A timeless aviator frame.")).not.toBeInTheDocument();
    expect(screen.getByText("Titan")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Vàng" })).toBeInTheDocument();
    // Intl puts a non-breaking space before "₫"; the matcher normalizes it.
    expect(screen.getByText("1.290.000 ₫")).toBeInTheDocument();
  });

  it("falls back to the English description when there is no Vietnamese one", () => {
    mockedUseProduct.mockReturnValue({ product: sampleProduct, isLoading: false, error: null });

    renderWithIntl(<ProductDetailPage slug="p1" />, { locale: "vi" });

    expect(screen.getByText("A timeless aviator frame.")).toBeInTheDocument();
  });

  it("renders a gallery with a main image and a thumbnail row for the remaining images", () => {
    mockedUseProduct.mockReturnValue({
      product: {
        ...sampleProduct,
        images: [
          { id: "img1", imageUrl: "/img-1.jpg", isThumbnail: true, sortOrder: 0, variantId: null, kind: "GALLERY" },
          { id: "img2", imageUrl: "/img-2.jpg", isThumbnail: false, sortOrder: 1, variantId: null, kind: "GALLERY" },
          { id: "img3", imageUrl: "/img-3.jpg", isThumbnail: false, sortOrder: 2, variantId: null, kind: "GALLERY" },
        ],
      },
      isLoading: false,
      error: null,
    });

    renderWithIntl(<ProductDetailPage slug="p1" />);

    const images = screen.getAllByRole("img", { name: "Aviator Classic" });
    expect(images).toHaveLength(3);
    expect(images[0]).toHaveAttribute("src", "/img-1.jpg");
    expect(images.map((image) => image.getAttribute("src"))).toEqual(
      expect.arrayContaining(["/img-1.jpg", "/img-2.jpg", "/img-3.jpg"]),
    );
  });

  it("falls back to a placeholder box, independently per image, when an image fails to load", () => {
    mockedUseProduct.mockReturnValue({
      product: {
        ...sampleProduct,
        images: [
          { id: "img1", imageUrl: "/img-1.jpg", isThumbnail: true, sortOrder: 0, variantId: null, kind: "GALLERY" },
          { id: "img2", imageUrl: "/img-2.jpg", isThumbnail: false, sortOrder: 1, variantId: null, kind: "GALLERY" },
        ],
      },
      isLoading: false,
      error: null,
    });

    renderWithIntl(<ProductDetailPage slug="p1" />);

    const [mainImage, thumbnailImage] = screen.getAllByRole("img", { name: "Aviator Classic" });
    fireEvent.error(mainImage);

    const images = screen.getAllByRole("img", { name: "Aviator Classic" });
    expect(images[0].tagName).toBe("DIV");
    expect(images[1]).toBe(thumbnailImage);
    expect(images[1].tagName).toBe("IMG");
  });
});
