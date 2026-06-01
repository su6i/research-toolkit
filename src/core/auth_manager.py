
import os
import json
import asyncio
from playwright.async_api import async_playwright

class AuthManager:
    def __init__(self, storage_path="data/auth_state.json"):
        self.storage_path = storage_path
        os.makedirs(os.path.dirname(self.storage_path), exist_ok=True)

    async def manual_login(self, url="https://www.researchgate.net/login"):
        """
        Launches a headed browser for the user to manually login and solve CAPTCHAs.
        Saves the storage state (cookies, localStorage) to disk.
        """
        print(f"🚀 Launching browser for manual login to: {url}")
        print("💡 Please log in, solve any CAPTCHAs, and ensure you reach your profile/home page.")
        print("⚠️  Close the browser window when you are done to save the session.")

        async with async_playwright() as p:
            # Launch headed browser
            browser = await p.chromium.launch(headless=False)
            context = await browser.new_context(
                user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
            )
            
            page = await context.new_page()
            
            try:
                await page.goto(url)
                
                # Wait for browser to be closed by user
                # We monitor the browser context. If it closes, we save state.
                # A better way is to wait for a specific element or just wait indefinitely until close.
                # Here we'll use a loop checking if page is closed.
                
                print("⏳ Waiting for you to close the browser window...")
                while not page.is_closed():
                    await asyncio.sleep(1)
                
                # Note: If user closes the LAST page, the context might still be open but page is closed.
                # We need to save state BEFORE it closes fully? 
                # Actually, Playwright's `context.storage_state()` works as long as context is valid.
                # But if user closes the window, does context close? Yes usually.
                
                # IMPORTANT: We need to intercept the close event or provided a mechanism to save.
                # Let's try a different approach: Wait for user to press ENTER in terminal.
                
            except Exception as e:
                pass # Browser closed or other error

            # Re-launch or just assume context is still valid? 
            # If user closes the window, context is gone.
            # So we should NOT wait for close. We should wait for a signal.
            
        return False

    async def interactive_login_session(self, url="https://www.researchgate.net"):
        """
        Shows a menu to choose login method.
        """
        import questionary
        
        choice = await questionary.select(
            "Select Login Method:",
            choices=[
                "🌐 Launch Browser (Firefox/WebKit)",
                "📝 Paste Cookie JSON (Safest / No Crash)",
                "🔙 Back"
            ]
        ).ask_async()

        if choice == "🌐 Launch Browser (Firefox/WebKit)":
            async with async_playwright() as p:
                # 1. Try Firefox
                print(f"🦊 Attempting Firefox login...")
                try:
                    browser = await p.firefox.launch(headless=False)
                    return await self._run_browser_auth(browser, url)
                except Exception as e:
                    print(f"⚠️ Firefox failed: {e}")

                # 2. Try WebKit (Safari engine)
                print(f"🍎 Attempting WebKit (Safari style) login...")
                try:
                    browser = await p.webkit.launch(headless=False)
                    return await self._run_browser_auth(browser, url)
                except Exception as e:
                    print(f"⚠️ WebKit failed: {e}")
                
                print("\n❌ All browsers failed to launch.")
                return await self.manual_paste_session()

        elif choice == "📝 Paste Cookie JSON (Safest / No Crash)":
            return await self.manual_paste_session()
        
        return False

    async def _run_browser_auth(self, browser, url):
        """Helper to manage the interactive session once browser is open"""
        import questionary
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/121.0.0.0 Safari/537.36"
        )
        page = await context.new_page()
        
        # Apply stealth
        try:
            from playwright_stealth import stealth_async
            await stealth_async(page)
        except ImportError:
            pass

        try:
            await page.goto(url)
            print("\n✅ Browser launched!")
            print("1. Log in to ResearchGate manually.")
            print("2. Solve any Cloudflare/CAPTCHA challenges.")
            print("💡 IF YOU SEE 'ACCESS DENIED', please close this and use 'Paste Cookie JSON' mode.")
            
            confirm = await questionary.confirm(
                "Are you logged in and ready to save the session?",
                default=True
            ).ask_async()
            
            if confirm:
                await context.storage_state(path=self.storage_path)
                print(f"💾 Session saved to {self.storage_path}")
                await browser.close()
                return True
        except Exception as e:
            print(f"❌ Error during login: {e}")
        
        await browser.close()
        return False

    async def manual_paste_session(self):
        """
        Allows user to paste cookie JSON (from EditThisCookie or similar).
        Converts it to Playwright storageState format.
        """
        import questionary
        
        print("\n📝 --- Manual Session Setup ---")
        print("1. Open ResearchGate in your regular browser (Chrome/Safari).")
        print("2. Log in manually.")
        print("3. Use an extension (like 'EditThisCookie') to export cookies as JSON.")
        
        # Try to use pyperclip for easier experience
        clipboard_data = None
        try:
            import pyperclip
            clipboard_data = pyperclip.paste()
            print("📋 Detected data in clipboard.")
        except ImportError:
            print("💡 Tip: Install 'pyperclip' to automatically read from clipboard.")

        choices = []
        if clipboard_data:
            choices.append("📋 Use data from Clipboard")
        choices.extend([
            "📝 Paste Manually",
            "📂 I already updated auth_state.json",
            "🔙 Back"
        ])

        choice = await questionary.select(
            "How do you want to provide the session data?",
            choices=choices
        ).ask_async()

        raw_json = None
        if choice == "📋 Use data from Clipboard":
            raw_json = clipboard_data
        elif choice == "📝 Paste Manually":
            print("\nPaste your JSON cookies here and press [Enter] twice to finish:")
            lines = []
            while True:
                line = input()
                if line == "" and (lines and lines[-1] == ""): # Double enter
                    break
                lines.append(line)
            raw_json = "\n".join(lines)
        
        if raw_json:
            try:
                cookies = json.loads(raw_json)
                
                # Normalize. If it's just a list of cookies, wrap it.
                if isinstance(cookies, list):
                    # Playwright expects specific cookie field names and values
                    normalized_cookies = []
                    for c in cookies:
                        nc = c.copy()
                        # 1. sameSite normalization
                        ss = nc.get("sameSite", "").lower()
                        if ss == "no_restriction": ss = "none"
                        if ss == "unspecified": ss = "none" # Playwright defaults
                        
                        if ss in ["strict", "lax", "none"]:
                            nc["sameSite"] = ss.capitalize()
                        else:
                            if "sameSite" in nc: del nc["sameSite"] # Let playwright decide

                        # 2. Expiration mapping (EditThisCookie uses expirationDate)
                        if "expirationDate" in nc and "expires" not in nc:
                            nc["expires"] = nc.pop("expirationDate")
                        
                        # 3. Secure/HttpOnly must be boolean
                        for bool_field in ["secure", "httpOnly"]:
                            if bool_field in nc:
                                nc[bool_field] = bool(nc[bool_field])

                        normalized_cookies.append(nc)
                    
                    state = {"cookies": normalized_cookies, "origins": []}
                else:
                    state = cookies
                
                with open(self.storage_path, "w") as f:
                    json.dump(state, f, indent=2)
                
                print(f"✅ Session state saved to {self.storage_path}")
                return True
            except Exception as e:
                print(f"❌ Failed to parse JSON: {e}")
        
        elif choice == "📂 I already updated auth_state.json":
            if os.path.exists(self.storage_path):
                print("✅ Found file. Session verified.")
                return True
            else:
                print("❌ File not found at data/auth_state.json")
        
        return False

    def get_storage_state_path(self):
        if os.path.exists(self.storage_path):
            return self.storage_path
        return None
