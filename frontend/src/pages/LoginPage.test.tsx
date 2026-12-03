import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LoginPage } from "./LoginPage";

describe("LoginPage", () => {
  it("muestra formulario en español (México) y accesos rápidos de los 5 roles demo", () => {
    render(<LoginPage />);
    expect(screen.getByText("HidroAgro")).toBeDefined();
    expect(screen.getByText("Iniciar sesión")).toBeDefined();

    // Clic en el botón rápido de Analista actualiza el campo correo
    const analistaBtn = screen.getByRole("button", { name: "Analista" });
    fireEvent.click(analistaBtn);
    const emailInput = screen.getByDisplayValue("analista@hidroagro.demo");
    expect(emailInput).toBeDefined();
  });
});
