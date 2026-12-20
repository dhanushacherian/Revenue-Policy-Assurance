const org = "10000000-0000-4000-8000-000000000001";
const scope = "20000000-0000-4000-8000-000000000001";
const token = sessionStorage.getItem("f05_auditor_token");

document.querySelector("#check-access")!.addEventListener("click", async () => {
  const status = document.querySelector("#http-status")!;
  const output = document.querySelector("#response")!;
  status.textContent = "Checking...";
  const response = await fetch(
    `http://127.0.0.1:8000/access/organizations/${org}/scopes/${scope}/grants`,
    { headers: { Authorization: `Bearer ${token}` } }
  );
  status.textContent = String(response.status);
  output.textContent = await response.text();
});
