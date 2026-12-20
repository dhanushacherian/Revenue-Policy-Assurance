import React from "react";
import { createRoot } from "react-dom/client";
import P01Access from "../src/P01Access";
import "../src/index.css";

const token = sessionStorage.getItem("f05_admin_token");
createRoot(document.getElementById("root")!).render(
  <P01Access accessToken={token} />
);
