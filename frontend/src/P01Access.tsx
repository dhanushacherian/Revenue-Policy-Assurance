import { useCallback, useEffect, useState } from "react";
import {
  createScope,
  createScopeGrant,
  getMyAccess,
  getMyOrganizations,
  getMyScopes,
  getScopeGrants,
  revokeScopeGrant,
  type AccessGrant,
  type AccessOrganization,
  type AccessScope,
  type MyAccessResponse,
} from "./api";

const GRANT_ROLES = [
  "Organization Administrator",
  "Policy Analyst",
  "Policy Approver",
  "Release Manager",
  "Governance Auditor",
  "Operations Owner",
];

interface P01AccessProps {
  accessToken: string | null;
}

export default function P01Access({ accessToken }: P01AccessProps) {
  const [identity, setIdentity] = useState<MyAccessResponse | null>(null);
  const [organizations, setOrganizations] = useState<AccessOrganization[]>([]);
  const [scopes, setScopes] = useState<AccessScope[]>([]);
  const [grants, setGrants] = useState<AccessGrant[]>([]);
  const [organizationId, setOrganizationId] = useState("");
  const [scopeId, setScopeId] = useState("");
  const [scopeName, setScopeName] = useState("");
  const [grantIssuer, setGrantIssuer] = useState("");
  const [grantSubject, setGrantSubject] = useState("");
  const [grantRole, setGrantRole] = useState(GRANT_ROLES[1]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  const selectedScope = scopes.find((scope) => scope.id === scopeId);
  const isAdministrator = identity?.grants.some(
    (grant) =>
      grant.organization_id === organizationId &&
      grant.scope_id === scopeId &&
      grant.role === "Organization Administrator",
  ) ?? false;

  const loadOrganizations = useCallback(async () => {
    if (!accessToken) return;

    setLoading(true);
    setError("");

    try {
      const [access, organizationData] = await Promise.all([
        getMyAccess(accessToken),
        getMyOrganizations(accessToken),
      ]);

      setIdentity(access);
      setOrganizations(organizationData);

      if (!organizationData.some((item) => item.id === organizationId)) {
        setOrganizationId(organizationData[0]?.id ?? "");
        setScopeId("");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load access information.");
    } finally {
      setLoading(false);
    }
  }, [accessToken, organizationId]);

  const loadScopes = useCallback(async () => {
    if (!accessToken || !organizationId) {
      setScopes([]);
      setScopeId("");
      return;
    }

    try {
      const data = await getMyScopes(accessToken, organizationId);
      setScopes(data);

      if (!data.some((item) => item.id === scopeId)) {
        setScopeId(data[0]?.id ?? "");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load scopes.");
      setScopes([]);
      setScopeId("");
    }
  }, [accessToken, organizationId, scopeId]);

  const loadGrants = useCallback(async () => {
    if (!accessToken || !organizationId || !scopeId) {
      setGrants([]);
      return;
    }

    try {
      const data = await getScopeGrants(accessToken, organizationId, scopeId);
      setGrants(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load grants.");
      setGrants([]);
    }
  }, [accessToken, organizationId, scopeId]);

  useEffect(() => {
    if (!accessToken) return;
    void loadOrganizations();
  }, [accessToken, loadOrganizations]);

  useEffect(() => {
    void loadScopes();
  }, [loadScopes]);

  useEffect(() => {
    void loadGrants();
  }, [loadGrants]);

  async function handleCreateScope() {
    if (!accessToken || !organizationId || !scopeId || !scopeName.trim()) return;

    setSaving(true);
    setError("");
    setMessage("");

    try {
      await createScope(accessToken, organizationId, scopeName.trim(), scopeId);
      setScopeName("");
      setMessage("Scope created. Your administrator grant was added by the server.");
      await loadScopes();
      await loadOrganizations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Scope creation failed.");
    } finally {
      setSaving(false);
    }
  }

  async function handleCreateGrant() {
    if (!accessToken || !organizationId || !scopeId) return;

    setSaving(true);
    setError("");
    setMessage("");

    try {
      await createScopeGrant(accessToken, organizationId, scopeId, {
        issuer: grantIssuer.trim(),
        subject: grantSubject.trim(),
        role: grantRole,
      });
      setGrantIssuer("");
      setGrantSubject("");
      setMessage("Grant created and recorded by the server.");
      await loadGrants();
      await loadOrganizations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Grant creation failed.");
    } finally {
      setSaving(false);
    }
  }

  async function handleRevokeGrant(grantId: string) {
    if (!accessToken || !organizationId || !scopeId) return;

    setSaving(true);
    setError("");
    setMessage("");

    try {
      await revokeScopeGrant(accessToken, organizationId, scopeId, grantId);
      setMessage("Grant revoked. Protected access will be checked again by the server.");
      await loadGrants();
      await loadOrganizations();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Grant revocation failed.");
    } finally {
      setSaving(false);
    }
  }

  if (!accessToken) {
    return (
      <section className="workspace p01-access">
        <div className="section-heading">
          <div>
            <p className="eyebrow">P01 · ORGANIZATION ACCESS</p>
            <h2>Scope Selector and Access</h2>
            <p className="section-copy">
              Organization and scope information is retrieved from the authenticated
              backend, not from browser-side sample data.
            </p>
          </div>
          <span className="access-status pending">Authentication pending</span>
        </div>

        <div className="panel access-notice" role="status">
          <h3>Identity provider not configured</h3>
          <p>
            Connect an approved OIDC provider to sign in and retrieve your
            organizations, scopes and role grants.
          </p>
          <p className="field-note">
            No test identity or manually entered token is accepted by this screen.
            Protected access remains unavailable until real authentication is integrated.
          </p>
        </div>
      </section>
    );
  }

  return (
    <section className="workspace p01-access">
      <div className="section-heading">
        <div>
          <p className="eyebrow">P01 · ORGANIZATION ACCESS</p>
          <h2>Scope Selector and Access</h2>
          <p className="section-copy">
            Select an authorized organization and scope to review access grants.
          </p>
        </div>
        <button className="secondary-button" onClick={() => void loadOrganizations()} disabled={loading}>
          {loading ? "Refreshing..." : "Refresh access"}
        </button>
      </div>

      {error && <div className="error-banner" role="alert">{error}</div>}
      {message && <p className="success-note" role="status">{message}</p>}

      <div className="access-grid">
        <section className="panel">
          <p className="eyebrow">CURRENT ACTOR</p>
          <h3>Authenticated identity</h3>
          <dl className="access-identity">
            <dt>Issuer</dt>
            <dd>{identity?.issuer ?? "Loading..."}</dd>
            <dt>Subject</dt>
            <dd>{identity?.subject ?? "Loading..."}</dd>
          </dl>
          <p className="field-note">
            This session uses a synthetic local development identity. Shared environments require configured OIDC validation.
          </p>
        </section>

        <section className="panel">
          <p className="eyebrow">ACTIVE SCOPE</p>
          <h3>Choose organization and scope</h3>

          <label className="access-label" htmlFor="p01-organization">Organization</label>
          <select
            id="p01-organization"
            value={organizationId}
            onChange={(event) => {
              setOrganizationId(event.target.value);
              setScopeId("");
              setGrants([]);
            }}
          >
            <option value="">Select an organization</option>
            {organizations.map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </select>

          <label className="access-label" htmlFor="p01-scope">Policy scope</label>
          <select
            id="p01-scope"
            value={scopeId}
            onChange={(event) => setScopeId(event.target.value)}
          >
            <option value="">Select a scope</option>
            {scopes.map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </select>

          {selectedScope && (
            <p className="field-note">Selected scope ID: {selectedScope.id}</p>
          )}
          {organizations.length === 0 && !loading && (
            <p className="field-note">No organizations are assigned to this identity.</p>
          )}
        </section>
      </div>

      {organizationId && scopeId && (
        <>
          <section className="panel access-panel">
            <div className="panel-heading">
              <div>
                <p className="eyebrow">SCOPE GRANTS</p>
                <h3>Role assignments</h3>
              </div>
              <span className="count-badge">{grants.length}</span>
            </div>

            {grants.length === 0 ? (
              <p className="field-note">No grants are available for this scope.</p>
            ) : (
              <div className="access-table-wrap">
                <table className="access-table">
                  <thead>
                    <tr>
                      <th>Subject</th>
                      <th>Role</th>
                      <th>Status</th>
                      <th>Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {grants.map((grant) => (
                      <tr key={grant.id}>
                        <td>
                          <strong>{grant.subject}</strong>
                          <small>{grant.issuer}</small>
                        </td>
                        <td>{grant.role}</td>
                        <td>
                          {grant.revoked_at ? "Revoked" : "Active"}
                        </td>
                        <td>
                          {!grant.revoked_at && isAdministrator && (
                            <button
                              className="text-button"
                              disabled={saving}
                              onClick={() => void handleRevokeGrant(grant.id)}
                            >
                              Revoke
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {isAdministrator && (
            <div className="access-grid">
              <section className="panel">
                <p className="eyebrow">SCOPE MANAGEMENT</p>
                <h3>Create a policy scope</h3>
                <label className="access-label" htmlFor="p01-new-scope">Scope name</label>
                <input
                  id="p01-new-scope"
                  value={scopeName}
                  onChange={(event) => setScopeName(event.target.value)}
                  maxLength={200}
                  placeholder="Enter scope name"
                />
                <button
                  className="primary-button access-submit"
                  disabled={saving || !scopeName.trim()}
                  onClick={() => void handleCreateScope()}
                >
                  Create scope
                </button>
                <p className="field-note">
                  The selected authorized scope is used for server-side administrator verification.
                </p>
              </section>

              <section className="panel">
                <p className="eyebrow">GRANT MANAGEMENT</p>
                <h3>Assign a role</h3>
                <label className="access-label" htmlFor="p01-issuer">OIDC issuer</label>
                <input
                  id="p01-issuer"
                  value={grantIssuer}
                  onChange={(event) => setGrantIssuer(event.target.value)}
                  maxLength={500}
                  placeholder="Exact trusted issuer URL"
                />
                <label className="access-label" htmlFor="p01-subject">Stable subject identifier</label>
                <input
                  id="p01-subject"
                  value={grantSubject}
                  onChange={(event) => setGrantSubject(event.target.value)}
                  maxLength={500}
                  placeholder="OIDC subject (sub)"
                />
                <label className="access-label" htmlFor="p01-role">Role</label>
                <select
                  id="p01-role"
                  value={grantRole}
                  onChange={(event) => setGrantRole(event.target.value)}
                >
                  {GRANT_ROLES.map((role) => (
                    <option key={role} value={role}>{role}</option>
                  ))}
                </select>
                <button
                  className="primary-button access-submit"
                  disabled={saving || !grantIssuer.trim() || !grantSubject.trim()}
                  onClick={() => void handleCreateGrant()}
                >
                  Assign role
                </button>
                <p className="field-note">
                  Approval and release permissions remain separate from administrator access.
                </p>
              </section>
            </div>
          )}

          {!isAdministrator && (
            <p className="field-note">
              Grant management is available only to an Organization Administrator
              authorized for this scope. The backend independently enforces this restriction.
            </p>
          )}
        </>
      )}
    </section>
  );
}
