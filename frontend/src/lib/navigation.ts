/** Leave the page with a full load, which drops everything the app holds in memory (forms, cached responses). */
export function hardRedirect(path: string) {
  window.location.replace(path);
}
