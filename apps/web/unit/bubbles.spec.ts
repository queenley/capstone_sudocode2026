import { test, expect } from "@playwright/test";
import { BUBBLE_CHARS, bubbles, sentences } from "../src/lib/bubbles";

test("sentences end at . ! ? … before a capital, not inside prices or abbreviations", () => {
  expect(sentences("Dạ có ạ. Máy giá 1.490.000đ, giao về TP. HCM. Mình đặt không ạ?")).toEqual([
    "Dạ có ạ.",
    "Máy giá 1.490.000đ, giao về TP. HCM.",
    "Mình đặt không ạ?",
  ]);
  expect(sentences("Thanh toán COD. Mã đơn OD600010.")).toEqual(["Thanh toán COD.", "Mã đơn OD600010."]);
  expect(sentences("Giao về Q. 7 ạ.")).toEqual(["Giao về Q. 7 ạ."]);
});

test("a short reply stays one bubble", () => {
  expect(bubbles("Dạ còn hàng ạ. Mình đặt không ạ?")).toEqual(["Dạ còn hàng ạ. Mình đặt không ạ?"]);
  expect(bubbles("")).toEqual([]);
});

test("a long reply is split into bubbles, a closing question apart, no sentence cut", () => {
  const reply =
    "Dạ máy lọc không khí AirPro 300 hợp phòng 25m² ạ, lọc được bụi mịn PM2.5 và khử mùi. " +
    "Giá hiện tại là 3.290.000đ, đang có ưu đãi miễn phí thu hộ COD. " +
    "Bên em giao trong 2 ngày ở nội thành. " +
    "Mình muốn em lên đơn luôn không ạ?";
  const shown = bubbles(reply);
  expect(shown.length).toBeGreaterThan(1);
  expect(shown.join(" ")).toBe(reply);
  expect(shown[shown.length - 1]).toBe("Mình muốn em lên đơn luôn không ạ?");
  for (const bubble of shown.slice(0, -1)) expect(bubble.length).toBeLessThanOrEqual(BUBBLE_CHARS);
});

test("streaming a sentence more never changes the bubbles already shown", () => {
  const parts = [
    "Dạ em đọc lại đơn: 1 Áo phao Warmly, giá 1.490.000đ, thanh toán khi nhận hàng, giao về 12 Lê Lợi.",
    "Dự kiến nhận ngày 18/10/2026.",
    "Mã đơn của mình là OD600010, nhân viên sẽ gọi xác nhận trước khi giao.",
    "Mình cần em hỗ trợ gì thêm không ạ?",
  ];
  let before: string[] = [];
  for (let i = 1; i <= parts.length; i++) {
    const now = bubbles(parts.slice(0, i).join(" "));
    expect(now.slice(0, Math.max(0, before.length - 1))).toEqual(before.slice(0, -1));
    before = now;
  }
});

test("a blank line starts a bubble; a short list stays one, its line breaks kept", () => {
  expect(bubbles("Dạ em chào anh.\n\nEm gửi mã QR bên dưới ạ.")).toEqual(["Dạ em chào anh.", "Em gửi mã QR bên dưới ạ."]);
  expect(bubbles("Bên em có 2 mẫu:\n- AirPure Pro\n- AirPure Y")).toEqual(["Bên em có 2 mẫu:\n- AirPure Pro\n- AirPure Y"]);
});
