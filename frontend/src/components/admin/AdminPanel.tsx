import { useEffect, useState, type FormEvent } from "react";
import { ShieldCheck, UserPlus } from "lucide-react";
import { api } from "../../api/client";
import { useAuthStore } from "../../store/useAuthStore";
import type { AuditLogEntry, CNLookupEntry, RoleName, User } from "../../types/api";

const ROLE_LABELS: Record<RoleName, string> = {
  admin: "Administrador",
  tecnico: "Técnico agrícola",
  analista: "Analista hidrológico",
  productor: "Productor agrícola",
  consulta: "Usuario de consulta",
};

export function AdminPanel() {
  const currentUser = useAuthStore((s) => s.user);
  const [users, setUsers] = useState<User[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogEntry[]>([]);
  const [cnEntries, setCnEntries] = useState<CNLookupEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [roleName, setRoleName] = useState<RoleName>("tecnico");

  const loadData = async () => {
    setLoading(true);
    setError(null);
    try {
      const [uList, logs, cnList] = await Promise.all([
        api.listUsers(),
        api.listAuditLog(),
        api.listCnTable(),
      ]);
      setUsers(uList);
      setAuditLogs(logs);
      setCnEntries(cnList);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al cargar administración.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, []);

  const handleCreateUser = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.createUser({ email, full_name: fullName, password, role_name: roleName });
      setEmail("");
      setFullName("");
      setPassword("");
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo crear el usuario.");
    }
  };

  const handleToggleActive = async (user: User) => {
    try {
      await api.updateUser(user.id, { is_active: !user.is_active });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al actualizar usuario.");
    }
  };

  const handleChangeRole = async (user: User, nextRole: RoleName) => {
    try {
      await api.updateUser(user.id, { role_name: nextRole });
      await loadData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error al cambiar rol.");
    }
  };

  return (
    <div className="h-full overflow-y-auto p-6">
      <div className="mx-auto max-w-6xl space-y-6">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-6 w-6 text-brand-600" />
          <div>
            <h1 className="text-xl font-bold">Administración de Usuarios y Auditoría (RBAC)</h1>
            <p className="text-xs text-slate-500">
              Control de acceso basado en los 5 roles definidos en RF-11 y registro de auditoría.
            </p>
          </div>
        </div>

        {error && (
          <div className="rounded-md border border-red-300 bg-red-50 px-3 py-2 text-xs text-red-800 dark:border-red-900 dark:bg-red-950/60 dark:text-red-200">
            {error}
          </div>
        )}

        {/* Formulario alta usuario */}
        <form
          onSubmit={handleCreateUser}
          className="grid grid-cols-1 gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm md:grid-cols-5 dark:border-slate-800 dark:bg-slate-900"
        >
          <input
            type="text"
            required
            placeholder="Nombre completo"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="email"
            required
            placeholder="Correo electrónico"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="Contraseña (mín. 8)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="rounded border border-slate-300 bg-white px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          />
          <select
            value={roleName}
            onChange={(e) => setRoleName(e.target.value as RoleName)}
            className="rounded border border-slate-300 bg-white px-2.5 py-2 text-xs dark:border-slate-700 dark:bg-slate-950"
          >
            {(Object.keys(ROLE_LABELS) as RoleName[]).map((r) => (
              <option key={r} value={r}>
                {ROLE_LABELS[r]}
              </option>
            ))}
          </select>
          <button
            type="submit"
            className="inline-flex items-center justify-center gap-1.5 rounded bg-brand-600 px-3 py-2 text-xs font-semibold text-white hover:bg-brand-700"
          >
            <UserPlus className="h-4 w-4" />
            Crear usuario
          </button>
        </form>

        {/* Tabla de usuarios */}
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-bold">Usuarios registrados ({users.length})</h2>
          {loading ? (
            <p className="text-xs text-slate-500">Cargando...</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-200 text-slate-500 dark:border-slate-800">
                  <tr>
                    <th className="py-2 pr-3">Nombre</th>
                    <th className="py-2 pr-3">Correo</th>
                    <th className="py-2 pr-3">Rol</th>
                    <th className="py-2 pr-3">Estado</th>
                    <th className="py-2 text-right">Acciones</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {users.map((u) => (
                    <tr key={u.id}>
                      <td className="py-2 pr-3 font-medium">{u.full_name}</td>
                      <td className="py-2 pr-3 font-mono text-[11px]">{u.email}</td>
                      <td className="py-2 pr-3">
                        <select
                          value={u.role.name}
                          disabled={u.id === currentUser?.id}
                          title={
                            u.id === currentUser?.id
                              ? "No puedes cambiar tu propio rol de administrador"
                              : "Cambiar rol"
                          }
                          onChange={(e) => handleChangeRole(u, e.target.value as RoleName)}
                          className="rounded border border-slate-300 bg-white px-2 py-1 text-xs disabled:opacity-50 dark:border-slate-700 dark:bg-slate-950"
                        >
                          {(Object.keys(ROLE_LABELS) as RoleName[]).map((r) => (
                            <option key={r} value={r}>
                              {ROLE_LABELS[r]}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td className="py-2 pr-3">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                            u.is_active
                              ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300"
                              : "bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-400"
                          }`}
                        >
                          {u.is_active ? "Activo" : "Inactivo"}
                        </span>
                      </td>
                      <td className="py-2 text-right">
                        <button
                          type="button"
                          disabled={u.id === currentUser?.id}
                          onClick={() => handleToggleActive(u)}
                          className="rounded border border-slate-300 px-2 py-1 text-[11px] hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-40 dark:border-slate-700 dark:hover:bg-slate-800"
                        >
                          {u.is_active ? "Desactivar" : "Activar"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Tabla CN configurable (RF-03) */}
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-1 text-sm font-bold">
            Tabla de Número de Curva (CN — NRCS TR-55, configurable)
          </h2>
          <p className="mb-3 text-[11px] text-slate-500">
            Modifica cualquier valor CN (30–99) para calibrar el modelo hidrológico a condiciones
            locales.
          </p>
          <div className="max-h-64 overflow-y-auto">
            <table className="w-full text-left text-[11px]">
              <thead className="sticky top-0 bg-slate-50 text-slate-500 dark:bg-slate-950">
                <tr>
                  <th className="px-2 py-1.5">Condición superficie</th>
                  <th className="px-2 py-1.5">Práctica</th>
                  <th className="px-2 py-1.5">HSG</th>
                  <th className="px-2 py-1.5">CN</th>
                  <th className="px-2 py-1.5">Descripción</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {cnEntries.map((entry) => (
                  <tr key={entry.id}>
                    <td className="px-2 py-1 font-medium">{entry.surface_condition}</td>
                    <td className="px-2 py-1">{entry.practice}</td>
                    <td className="px-2 py-1 font-bold">{entry.hsg_group}</td>
                    <td className="px-2 py-1">
                      <input
                        type="number"
                        min={30}
                        max={99}
                        defaultValue={entry.cn_value}
                        onBlur={(e) => {
                          const val = Number(e.target.value);
                          if (val >= 30 && val <= 99 && val !== entry.cn_value) {
                            void api
                              .updateCnEntry(entry.id, val)
                              .then(() => loadData())
                              .catch((err) =>
                                setError(
                                  err instanceof Error ? err.message : "No se pudo actualizar CN.",
                                ),
                              );
                          }
                        }}
                        className="w-16 rounded border border-slate-300 bg-white px-1.5 py-0.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                      />
                    </td>
                    <td className="px-2 py-1 text-slate-500">{entry.description}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Bitácora de auditoría */}
        <div className="rounded-lg border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="mb-3 text-sm font-bold">Bitácora de auditoría reciente</h2>
          <div className="max-h-72 overflow-y-auto">
            <table className="w-full text-left text-[11px]">
              <thead className="sticky top-0 bg-slate-50 text-slate-500 dark:bg-slate-950">
                <tr>
                  <th className="px-2 py-1.5">Fecha</th>
                  <th className="px-2 py-1.5">Acción</th>
                  <th className="px-2 py-1.5">Recurso</th>
                  <th className="px-2 py-1.5">Detalle</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                {auditLogs.map((log) => (
                  <tr key={log.id}>
                    <td className="px-2 py-1.5 font-mono text-[10px] text-slate-500">
                      {new Date(log.created_at).toLocaleString("es-MX")}
                    </td>
                    <td className="px-2 py-1.5 font-semibold">{log.action}</td>
                    <td className="px-2 py-1.5">{log.resource_type}</td>
                    <td className="px-2 py-1.5 font-mono text-[10px] text-slate-500">
                      {JSON.stringify(log.metadata_json)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
