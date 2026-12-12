"use client";
import Link from "next/link";
import React, { useEffect, useMemo, useRef, useState } from "react";
import ProductCard from "@/components/product/ProductCard";
import Icon from "@/components/ui/Icon";
import { categoryName, discountPercent, fetchProducts, ShopProduct } from "@/lib/catalog";
import { shopContext } from "@/lib/shop-context";
import { RANGE, ROWS, TERMS } from "./content";

// The home page's sections, in page order (HomeStore, app/(shop)/page.tsx): a store front, as shoppers expect one.
// A hero of the four departments as cut-out photographs on the brand green; then the products lead the page.

/** The hero's four departments: the listing each opens, its cut-out photograph (public/hero, cut from the
 * catalogue's own pictures) and where it stands on the green disc. */
const HERO_ITEMS: { slug: string; picture: string; alt: string; width: number; height: number; spot: string }[] = [
  { slug: "thoi-trang/ao-khoac", picture: "/hero/coat.webp", alt: "Người mẫu mặc áo khoác dáng dài màu đen", width: 460, height: 932, spot: "coat" },
  { slug: "gia-dung/may-loc-khong-khi", picture: "/hero/purifier.webp", alt: "Máy lọc không khí trụ tròn màu trắng", width: 276, height: 537, spot: "purifier" },
  { slug: "thoi-trang/giay", picture: "/hero/shoes.webp", alt: "Đôi giày chạy địa hình màu xám dây cam", width: 537, height: 819, spot: "shoes" },
  { slug: "me-be", picture: "/hero/bottles.webp", alt: "Hai bình sữa cho bé", width: 387, height: 374, spot: "bottles" },
];

/**
 * The hero: the shop's promise on the left; in the right corner a deep green disc holding the four departments as
 * cut-out photographs, each a link to its listing with a glass label of its name and how many products it holds.
 * Everything rises in once on load (CSS, reduced motion rests); a photograph lifts and its shadow deepens under
 * the pointer or the keyboard.
 */
export function HomeHero({ products }: { products: ShopProduct[] | null }) {
  const count = (slug: string) =>
    (products || []).filter((p) => p.category === slug || p.category.startsWith(slug + "/")).length;
  return (
    <section className="s-home-hero s-home-block" data-enter aria-labelledby="home-h">
      <div className="s-wrap s-home-hero__row">
        <div className="s-home-hero__copy">
          <p className="s-home-hero__eyebrow">Hàng chính hãng · bảo hành đến 36 tháng</p>
          <h1 id="home-h" className="s-home-hero__h1">
            Gia dụng, thời trang <span>và đồ mẹ bé chính hãng</span>
          </h1>
          <p className="s-home-hero__lead">
            Máy lọc không khí, giày, áo khoác và đồ cho bé từ các hãng chính hãng. Nội thành giao trong 1–2 ngày,
            trả tiền khi nhận hàng.
          </p>
          <div className="s-home-hero__actions">
            <Link className="s-btn s-btn-lg s-home-hero__buy" href="/khuyen-mai">Xem ưu đãi</Link>
            <button type="button" className="s-btn s-btn-lg s-home-hero__ask" onClick={() => shopContext.openChat()}>
              <Icon name="assistant" size={20} /> Hỏi tư vấn
            </button>
          </div>
          <ul className="s-home-hero__facts">
            <li><strong>Miễn phí giao</strong> từ 2.000.000₫</li>
            <li><strong>Đổi trả</strong> trong 7 ngày</li>
          </ul>
        </div>
        <div className="s-home-hero__stage">
          <span className="s-home-hero__disc" aria-hidden="true" />
          {HERO_ITEMS.map((item, i) => {
            const n = count(item.slug);
            return (
              <Link key={item.slug} href={`/danh-muc/${item.slug}`}
                className={`s-home-hero__item s-home-hero__item--${item.spot}`}
                style={{ "--i": i } as React.CSSProperties}>
                <img src={item.picture} alt={item.alt} width={item.width} height={item.height}
                  loading="eager" decoding="async" />
                <span className="s-home-hero__chip">
                  <strong>{categoryName(item.slug)}</strong>
                  <span>{products ? `${n} sản phẩm` : "Xem ngay"} →</span>
                </span>
              </Link>
            );
          })}
        </div>
      </div>
    </section>
  );
}

/** The departments as small pictures in one row: a shortcut to each listing. */
export function CategoryStrip() {
  return (
    <nav className="s-wrap s-home-cats" aria-label="Danh mục">
      {RANGE.map((item) => (
        <Link key={item.slug} className="s-home-cat" href={`/danh-muc/${item.slug}`}>
          <span className="s-home-cat__pic"><img src={item.picture} alt="" width={96} height={96} loading="lazy" decoding="async" /></span>
          <span>{categoryName(item.slug)}</span>
        </Link>
      ))}
    </nav>
  );
}

/** The shop's catalogue, read once for the whole page. */
function useProducts() {
  const [products, setProducts] = useState<ShopProduct[] | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    fetchProducts()
      .then((all) => { if (active) setProducts(all); })
      .catch(() => { if (active) setFailed(true); });
    return () => { active = false; };
  }, []);
  return { products, failed };
}

/** With a photograph, then in stock, then the deepest discount: what a shop puts in its window. */
function byAppeal(a: ShopProduct, b: ShopProduct) {
  return Number(Boolean(b.image)) - Number(Boolean(a.image))
    || Number(b.available > 0) - Number(a.available > 0)
    || discountPercent(b.price, b.listPrice) - discountPercent(a.price, a.listPrice);
}

/** One product from each category in turn, so the window shows the whole shop, not one department. */
function featured(products: ShopProduct[], count: number): ShopProduct[] {
  const groups = new Map<string, ShopProduct[]>();
  for (const product of [...products].sort(byAppeal)) {
    const key = product.category;
    groups.set(key, [...(groups.get(key) || []), product]);
  }
  const lists = [...groups.values()];
  const picked: ShopProduct[] = [];
  for (let round = 0; picked.length < count && lists.some((list) => list.length > round); round++) {
    for (const list of lists) if (list[round] && picked.length < count) picked.push(list[round]);
  }
  return picked;
}

function inCategory(product: ShopProduct, row: (typeof ROWS)[number]) {
  const inside = row.slugs.some((slug) => product.category === slug || product.category.startsWith(slug + "/"));
  return inside && !row.except?.some((slug) => product.category === slug || product.category.startsWith(slug + "/"));
}

const SLIDE_MS = 4000;

/** "Sản phẩm nổi bật": four at a time, moving on by one every few seconds; arrows, a pause, and a swipe on a phone. */
function FeaturedCarousel({ products }: { products: ShopProduct[] }) {
  const track = useRef<HTMLDivElement>(null);
  const [paused, setPaused] = useState(false);
  const [held, setHeld] = useState(false);
  const [still, setStill] = useState(false);

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setStill(query.matches);
    update();
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);

  function step(direction: 1 | -1) {
    const el = track.current;
    const card = el?.querySelector<HTMLElement>(".s-home-slide");
    if (!el || !card) return;
    const width = card.offsetWidth + parseFloat(getComputedStyle(el).columnGap || "16");
    const end = el.scrollWidth - el.clientWidth - 4;
    const left = direction > 0 && el.scrollLeft >= end ? 0
      : direction < 0 && el.scrollLeft <= 4 ? el.scrollWidth
        : el.scrollLeft + direction * width;
    el.scrollTo({ left, behavior: still ? "auto" : "smooth" });
  }

  useEffect(() => {
    if (paused || held || still || products.length <= 4) return;
    const timer = window.setInterval(() => step(1), SLIDE_MS);
    return () => window.clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [paused, held, still, products.length]);

  return (
    <div className="s-home-carousel" onMouseEnter={() => setHeld(true)} onMouseLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)} onBlur={() => setHeld(false)}>
      <div className="s-home-carousel__controls">
        <button type="button" className="s-home-round" onClick={() => step(-1)} aria-label="Sản phẩm trước">‹</button>
        <button type="button" className="s-home-round" onClick={() => step(1)} aria-label="Sản phẩm tiếp theo">›</button>
        {!still && products.length > 4 && (
          <button type="button" className="s-home-pause" onClick={() => setPaused((value) => !value)} aria-pressed={paused}>
            {paused ? "Chạy tiếp" : "Tạm dừng"}
          </button>
        )}
      </div>
      <div className="s-home-track" ref={track} aria-roledescription="băng chuyền" aria-label="Sản phẩm nổi bật">
        {products.map((product, index) => (
          <div className="s-home-slide" key={product.ref} aria-roledescription="trang" aria-label={`${index + 1} / ${products.length}`}>
            <ProductCard product={product} />
          </div>
        ))}
      </div>
    </div>
  );
}

function Skeleton() {
  return (
    <div className="s-grid s-home-grid" aria-hidden="true">
      {[0, 1, 2, 3].map((i) => <div className="s-home-skeleton" key={i} />)}
    </div>
  );
}

/** The whole page: the catalogue is read once; the hero counts each department, the featured row takes twelve. */
export function HomeStore() {
  const { products, failed } = useProducts();
  const showcase = useMemo(() => (products ? featured(products, 12) : null), [products]);
  return (
    <>
      <HomeHero products={products} />
      <CategoryStrip />
      <ProductSections products={products} failed={failed} showcase={showcase || []} />
      <TermsStrip />
    </>
  );
}

/** The featured window, then one row of four per department, each with a link to all of it. */
function ProductSections({ products, failed, showcase }: {
  products: ShopProduct[] | null; failed: boolean; showcase: ShopProduct[];
}) {
  const rows = useMemo(
    () => ROWS.map((row) => ({ ...row, items: (products || []).filter((p) => inCategory(p, row)).sort(byAppeal).slice(0, 4) }))
      .filter((row) => !products || row.items.length > 0),
    [products],
  );
  if (failed) {
    return (
      <section className="s-wrap s-home-section s-home-block">
        <p className="s-muted">Chưa tải được sản phẩm. <Link href="/danh-muc/gia-dung">Xem danh mục Gia dụng</Link></p>
      </section>
    );
  }
  return (
    <>
      {(!products || showcase.length > 0) && <section className="s-wrap s-home-section s-home-block" aria-labelledby="noi-bat-h">
        <div className="s-home-head">
          <h2 id="noi-bat-h">Sản phẩm nổi bật</h2>
          <Link className="s-home-more" href="/khuyen-mai">Xem tất cả ưu đãi →</Link>
        </div>
        {products ? <FeaturedCarousel products={showcase} /> : <Skeleton />}
      </section>}
      {rows.map((row) => (
        <section className="s-wrap s-home-section s-home-block" key={row.id} aria-labelledby={`${row.id}-h`}>
          <div className="s-home-head">
            <h2 id={`${row.id}-h`}>{row.title}</h2>
            <Link className="s-home-more" href={`/danh-muc/${row.href}`}>Xem thêm →</Link>
          </div>
          {products ? (
            <div className="s-grid s-home-grid">
              {row.items.map((product) => <ProductCard key={product.ref} product={product} />)}
            </div>
          ) : <Skeleton />}
        </section>
      ))}
    </>
  );
}

/** Delivery, payment, returns and warranty in one band, each with its figure. */
export function TermsStrip() {
  return (
    <section className="s-home-terms s-home-block" aria-labelledby="mua-hang-h">
      <div className="s-wrap">
        <div className="s-home-head">
          <h2 id="mua-hang-h">Mua sắm tại Quivo</h2>
          <Link className="s-home-more" href="/chinh-sach">Đọc chính sách →</Link>
        </div>
        <ul className="s-home-terms__list">
          {TERMS.map((term) => (
            <li key={term.name}>
              <strong>{term.name}</strong>
              <span className="s-home-terms__value">{term.value}</span>
              <p>{term.line}</p>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
