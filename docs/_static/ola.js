// Copyright (C) 2025-2026 Erik Medeossi
// This file is part of Open Lab Automation.
// Licensed under the GNU General Public License v3.0; see the LICENSE file.

document.addEventListener("DOMContentLoaded", () => {
  // Another language opens at the same heading
  document.querySelectorAll(".ola-languages a").forEach((link) => {
    link.addEventListener("click", () => { link.hash = window.location.hash; });
  });
  // A click on a picture opens it at its full size
  document.querySelectorAll("article img").forEach((picture) => {
    if (picture.closest("a")) return;
    const link = document.createElement("a");
    link.className = "ola-picture";
    link.href = picture.getAttribute("src");
    picture.replaceWith(link);
    link.append(picture);
  });
});
