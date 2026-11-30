import { describe, it, expect, vi } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import TerminalToolbar from "../../src/menu/tools/terminal/components/TerminalToolbar";
import type { TerminalSession } from "../../src/menu/tools/terminal/types";

describe("Terminal Settings & Customization", () => {
    it("renders settings button on TerminalToolbar and triggers callback", () => {
        const onOpenSettings = vi.fn();
        const mockSession: TerminalSession = {
            id: "s1",
            title: "PowerShell",
            shell_id: "powershell",
            cwd: "C:\\Users\\Test"
        };

        render(
            <TerminalToolbar
                activeSession={mockSession}
                onOpenSettingsModal={onOpenSettings}
            />
        );

        const settingsBtn = screen.getByRole("button", { name: "tools.terminal.settings_title" });
        expect(settingsBtn).toBeInTheDocument();
        fireEvent.click(settingsBtn);
        expect(onOpenSettings).toHaveBeenCalledTimes(1);
    });
});
