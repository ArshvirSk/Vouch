import test from "node:test";
import assert from "node:assert/strict";

import { assertNoE2eAuth, findE2eAuth } from "./check-no-e2e-auth.mjs";

test("passes when the flag is absent", () => {
  assert.equal(findE2eAuth({}), null);
  assert.doesNotThrow(() => assertNoE2eAuth({}));
});

test("passes when the flag is empty", () => {
  assert.equal(findE2eAuth({ NEXT_PUBLIC_E2E_AUTH: "" }), null);
  assert.doesNotThrow(() => assertNoE2eAuth({ NEXT_PUBLIC_E2E_AUTH: "" }));
});

test("fails when the flag is true", () => {
  assert.throws(
    () => assertNoE2eAuth({ NEXT_PUBLIC_E2E_AUTH: "true" }),
    /must not appear in a production build/
  );
});

test("fails on any non-empty value", () => {
  for (const value of ["0", "false", "1", "yes"]) {
    assert.throws(() => assertNoE2eAuth({ NEXT_PUBLIC_E2E_AUTH: value }));
  }
});
