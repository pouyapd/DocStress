import "@testing-library/jest-dom/vitest";
import { cleanup, configure } from "@testing-library/react";
import { afterEach } from "vitest";

// The default wait of 1 s is too short on a busy machine; vitest itself stops a test after 5 s.
configure({ asyncUtilTimeout: 4000 });

afterEach(() => {
  cleanup();
  window.location.hash = "";
});
