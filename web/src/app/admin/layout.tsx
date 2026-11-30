import AppHeader from "@/components/bc/AppHeader";
import CommandPalette from "@/components/bc/CommandPalette";
import AdminGate from "@/components/admin/AdminGate";
import AdminNav from "@/components/admin/AdminNav";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <AppHeader />
      <CommandPalette />
      <main style={{ maxWidth: 1180, margin: "0 auto", padding: "40px 24px 96px" }}>
        <AdminGate>
          <AdminNav />
          {children}
        </AdminGate>
      </main>
    </>
  );
}
