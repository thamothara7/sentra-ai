import { defineConfig } from "@playwright/test";

const origin = "http://127.0.0.1:4176";
export default defineConfig({
  testDir: "./tests",
  use: { baseURL: origin, trace: "retain-on-failure" },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 900 } } },
    {
      name: "phone",
      use: {
        viewport: { width: 390, height: 844 },
        isMobile: true,
        hasTouch: true,
      },
    },
  ],
  webServer: {
    command: "npm run start -- --hostname 127.0.0.1 --port 4176",
    url: origin,
  },
});
