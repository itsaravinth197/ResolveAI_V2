import { describe, expect, it } from "vitest";
import { applyTheme, currentTheme } from "../theme";
describe("theme", () => {
  it("applies and remembers the dark theme", () => {
    applyTheme("dark"); expect(document.documentElement.classList.contains("dark")).toBe(true); expect(currentTheme()).toBe("dark");
    applyTheme("light"); expect(document.documentElement.classList.contains("dark")).toBe(false);
  });
});
