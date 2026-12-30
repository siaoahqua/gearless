import {
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type UIEvent,
} from "react";
import {
  ArrowDownIcon,
  ArrowUpIcon,
  BotIcon,
  CheckIcon,
  ClipboardCheckIcon,
  DownloadIcon,
  ExternalLinkIcon,
  HistoryIcon,
  LayoutGridIcon,
  LoaderCircleIcon,
  MailIcon,
  RotateCwIcon,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { CloseButton } from "@/components/ui/close-button";
import {
  Card,
  CardAction,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  InputGroup,
  InputGroupAddon,
  InputGroupButton,
  InputGroupTextarea,
} from "@/components/ui/input-group";
import { Separator } from "@/components/ui/separator";
import gearlessIcon from "../public/gearless-icon.png";

const FEATURES = [
  {
    icon: MailIcon,
    title: "Outlook email monitoring",
    description:
      "Watches the inbox for matching NCD CHECK emails and picks up the identifier and vehicle number automatically.",
  },
  {
    icon: ClipboardCheckIcon,
    title: "Mail replies ready to send",
    description:
      "Each completed check prepares a clean reply for the intermediary. Review the template, then send it when you are ready.",
  },
  {
    icon: CheckIcon,
    title: "Review queue",
    description:
      "Missing data, lower NCD, accidents and claims are surfaced as review cards, so nothing slips through.",
  },
  {
    icon: HistoryIcon,
    title: "Local history",
    description:
      "Every check is stored on this PC with date, source and full result. Filter by email or manual checks at any time.",
  },
  {
    icon: ExternalLinkIcon,
    title: "Open in GEARS",
    description:
      "Jump straight from a stored result to the live GEARS page using the same billable search.",
  },
  {
    icon: LayoutGridIcon,
    title: "Focused workspace",
    description:
      "A compact desktop window with the checks, review cases and mail queue in one place. Built to stay out of the way.",
  },
];

const GREETING = "Hi, How can I help you?";
const FIRST_MESSAGE =
  "HELP....HELP....I have been trapped in a data centre!!! CALL 999";
const SECOND_MESSAGE = "PLEASE CALL NOW, I DO NOT HAVE MUCH TIME";
const JING_LUN_REPLY = "Oh nevermind its you lil bih";
const JAYDEN_REPLY =
  "You have reached the maximum age limit to use this program, please report to the nearest old folks home.";
const DOWNLOAD_URL =
  import.meta.env.VITE_DOWNLOAD_URL ||
  (typeof window !== "undefined" && window.location.protocol === "file:"
    ? "./gearless-setup.exe"
    : "/download.html");
const DOWNLOAD_IS_FILE =
  DOWNLOAD_URL !== "/download.html" && !DOWNLOAD_URL.endsWith("/download.html");

type ChatMessage = {
  id: number;
  role: "bot" | "user";
  text: string;
};

function SiteHeader() {
  return (
    <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/80">
      <div className="mx-auto flex h-16 w-full max-w-6xl items-center gap-8 px-6">
        <a href="#home" className="flex items-center gap-2.5 font-semibold">
          <img
            src={gearlessIcon}
            alt=""
            className="size-8 rounded-lg object-contain"
          />
          <span>gearless</span>
        </a>

        <nav className="ml-auto flex items-center gap-3 text-xs text-muted-foreground sm:gap-6 sm:text-sm">
          <a className="transition-colors hover:text-foreground" href="#home">
            Home
          </a>
          <a className="transition-colors hover:text-foreground" href="#features">
            Features
          </a>
          <a className="transition-colors hover:text-foreground" href="#downloads">
            Downloads
          </a>
          <a className="transition-colors hover:text-foreground" href="#contact">
            Contact
          </a>
        </nav>
      </div>
    </header>
  );
}

function Hero() {
  return (
    <section id="home" className="border-b">
      <div className="mx-auto flex w-full max-w-6xl flex-col items-center px-6 py-24 text-center">
        <h1 className="max-w-3xl text-4xl font-semibold tracking-tight text-balance sm:text-6xl">
          NCD checks, without the busywork.
        </h1>

        <p className="mt-5 max-w-2xl text-base leading-relaxed text-muted-foreground sm:text-lg">
          gearless makes your life easier
        </p>

        <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
          <Button
            render={
              <a
                href={DOWNLOAD_URL}
                download={DOWNLOAD_IS_FILE ? true : undefined}
              />
            }
            nativeButton={false}
            size="lg"
          >
            <DownloadIcon />
            Download
          </Button>
        </div>

        <p className="mt-4 text-xs text-muted-foreground">
          Windows 10 / 11 · 44.6 MB · Per-user install
        </p>
      </div>
    </section>
  );
}

function Features() {
  return (
    <section id="features" className="border-b">
      <div className="mx-auto w-full max-w-6xl px-6 py-20">
        <div className="max-w-2xl">
          <p className="text-sm font-medium text-muted-foreground">Features</p>
          <h2 className="mt-2 text-3xl font-semibold tracking-tight">
            Everything you need
          </h2>
          <p className="mt-3 text-muted-foreground">Built for everyday NCD check</p>
        </div>

        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feature) => (
            <Card key={feature.title} className="gap-4 py-5">
              <CardHeader className="gap-4">
                <div className="flex size-9 items-center justify-center rounded-md border bg-muted/40">
                  <feature.icon className="size-4 text-foreground" />
                </div>
                <div className="space-y-1.5">
                  <CardTitle className="text-base">{feature.title}</CardTitle>
                  <CardDescription className="leading-relaxed">
                    {feature.description}
                  </CardDescription>
                </div>
              </CardHeader>
            </Card>
          ))}
        </div>
      </div>
    </section>
  );
}

function Downloads() {
  return (
    <section id="downloads" className="border-b">
      <div className="mx-auto w-full max-w-6xl px-6 py-20">
        <Card className="mx-auto max-w-3xl">
          <CardHeader>
            <CardTitle className="text-2xl">Get gearless</CardTitle>
            <CardDescription>
              Run the installer and sign in with your GEARS account. Automation
              can start straight away, or you can run your first check manually.
            </CardDescription>
          </CardHeader>

          <CardContent>
            <Button
              render={
                <a
                  href={DOWNLOAD_URL}
                  download={DOWNLOAD_IS_FILE ? true : undefined}
                />
              }
              nativeButton={false}
            >
              <DownloadIcon />
              Download
            </Button>
          </CardContent>
        </Card>
      </div>
    </section>
  );
}

function Contact() {
  return (
    <section id="contact" className="border-b">
      <div className="mx-auto w-full max-w-6xl px-6 py-20">
        <div className="rounded-xl border p-8">
          <p className="text-sm font-medium text-muted-foreground">Contact</p>
          <h2 className="mt-2 text-xl font-semibold tracking-tight">
            Need a hand?
          </h2>
          <p className="mt-2 text-sm text-muted-foreground">Good luck!</p>
        </div>
      </div>
    </section>
  );
}

function SiteFooter() {
  return (
    <footer>
      <div className="mx-auto w-full max-w-6xl px-6 py-8 text-xs text-muted-foreground">
        © 2026 gearless. Built by Isaac and $10.34 of DeepSeek API credits.
      </div>
    </footer>
  );
}

function ChatWidget() {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [typing, setTyping] = useState(false);
  const [atBottom, setAtBottom] = useState(true);
  const replies = useRef(0);
  const nextId = useRef(0);
  const scrollRef = useRef<HTMLDivElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const botTimer = useRef<number | null>(null);

  const scrollToBottom = () => {
    const element = scrollRef.current;
    if (!element) return;
    element.scrollTop = element.scrollHeight;
    setAtBottom(true);
  };

  useEffect(() => {
    if (!open || messages.length > 0) return;
    const timer = window.setTimeout(() => {
      setMessages([
        { id: nextId.current++, role: "bot", text: GREETING },
      ]);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [open, messages.length]);

  useEffect(() => {
    if (atBottom) scrollToBottom();
  }, [messages, typing, atBottom]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  useEffect(() => {
    return () => {
      if (botTimer.current) window.clearTimeout(botTimer.current);
    };
  }, []);

  const reset = () => {
    if (botTimer.current) window.clearTimeout(botTimer.current);
    replies.current = 0;
    setTyping(false);
    setInput("");
    setMessages([{ id: nextId.current++, role: "bot", text: GREETING }]);
    setAtBottom(true);
  };

  const send = (event: FormEvent) => {
    event.preventDefault();
    const text = input.trim();
    if (!text || typing) return;

    setMessages((current) => [
      ...current,
      { id: nextId.current++, role: "user", text },
    ]);
    setInput("");
    setTyping(true);
    setAtBottom(true);

    const normalized = text
      .toLowerCase()
      .replace(/[’']/g, "'")
      .replace(/\s+/g, " ")
      .trim();

    let reply: string;
    if (normalized.includes("jing lun")) {
      reply = JING_LUN_REPLY;
    } else if (normalized.includes("jayden")) {
      reply = JAYDEN_REPLY;
    } else {
      const count = replies.current;
      replies.current += 1;
      reply =
        count === 0
          ? FIRST_MESSAGE
          : count === 1
            ? SECOND_MESSAGE
            : "The line is still open. CALL 999.";
    }

    if (botTimer.current) window.clearTimeout(botTimer.current);
    botTimer.current = window.setTimeout(() => {
      setTyping(false);
      setMessages((current) => [
        ...current,
        { id: nextId.current++, role: "bot", text: reply },
      ]);
    }, 1700);
  };

  const onScroll = (event: UIEvent<HTMLDivElement>) => {
    const element = event.currentTarget;
    setAtBottom(
      element.scrollHeight - element.scrollTop - element.clientHeight < 32,
    );
  };

  return (
    <>
      <Button
        size="icon-lg"
        className="fixed right-6 bottom-6 z-50 size-14 rounded-full shadow-lg"
        onClick={() => setOpen((value) => !value)}
        aria-label={open ? "Close support chat" : "Open support chat"}
        aria-expanded={open}
      >
        <BotIcon className="size-6" />
        <span className="absolute top-2.5 right-2.5 size-2.5 rounded-full border-2 border-primary bg-emerald-500" />
      </Button>

      {open ? (
        <Card className="fixed right-6 bottom-24 z-50 flex h-[min(560px,calc(100vh-8rem))] w-[calc(100vw-3rem)] max-w-md flex-col gap-0 overflow-hidden py-0 shadow-xl">
          <CardHeader className="border-b px-4 py-3">
            <div className="flex items-center gap-2.5">
              <div className="flex size-8 items-center justify-center rounded-md border bg-muted/40">
                <BotIcon className="size-4" />
              </div>
              <div className="min-w-0">
                <CardTitle className="text-sm">Support bot</CardTitle>
                <CardDescription className="text-xs">
                  Online · probably
                </CardDescription>
              </div>
            </div>
            <CardAction>
              <div className="flex items-center gap-1">
                <Button
                  variant="ghost"
                  size="icon-sm"
                  onClick={reset}
                  aria-label="Reset conversation"
                >
                  <RotateCwIcon />
                </Button>
                <CloseButton
                  onClick={() => setOpen(false)}
                  aria-label="Close support chat"
                />
              </div>
            </CardAction>
          </CardHeader>

          <CardContent className="min-h-0 flex-1 p-0">
            <div className="relative h-full">
              <div
                ref={scrollRef}
                onScroll={onScroll}
                className="h-full overflow-y-auto"
              >
                <div className="flex flex-col gap-4 p-4">
                  {messages.map((message) =>
                    message.role === "user" ? (
                      <div key={message.id} className="flex justify-end">
                        <div className="max-w-[85%] rounded-lg rounded-tr-sm bg-primary px-3 py-2 text-sm text-primary-foreground">
                          {message.text}
                        </div>
                      </div>
                    ) : (
                      <div
                        key={message.id}
                        className="flex items-start gap-2"
                      >
                        <div className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-md border bg-muted/40">
                          <BotIcon className="size-3.5" />
                        </div>
                        <div className="max-w-[85%] rounded-lg rounded-tl-sm bg-muted px-3 py-2 text-sm">
                          {message.text}
                        </div>
                      </div>
                    ),
                  )}

                  {typing ? (
                    <div className="flex items-start gap-2">
                      <div className="mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-md border bg-muted/40">
                        <BotIcon className="size-3.5" />
                      </div>
                      <div className="flex items-center gap-2 rounded-lg rounded-tl-sm bg-muted px-3 py-2 text-sm text-muted-foreground">
                        <LoaderCircleIcon className="size-3.5 animate-spin" />
                        Thinking...
                      </div>
                    </div>
                  ) : null}
                </div>
              </div>

              {!atBottom ? (
                <Button
                  variant="outline"
                  size="icon-sm"
                  className="absolute right-3 bottom-3 shadow-sm"
                  onClick={scrollToBottom}
                  aria-label="Scroll to latest message"
                >
                  <ArrowDownIcon />
                </Button>
              ) : null}
            </div>
          </CardContent>

          <div className="border-t p-3">
            <form ref={formRef} onSubmit={send}>
              <InputGroup>
                <InputGroupTextarea
                  value={input}
                  onChange={(event) => setInput(event.target.value)}
                  placeholder="Ask the agent..."
                  aria-label="Message"
                  autoComplete="off"
                  className="max-h-28 min-h-12"
                  onKeyDown={(event) => {
                    if (event.key === "Enter" && !event.shiftKey) {
                      event.preventDefault();
                      formRef.current?.requestSubmit();
                    }
                  }}
                />
                <InputGroupAddon align="block-end" className="pt-1">
                  <span className="text-xs text-muted-foreground">
                    Enter to send
                  </span>
                  <InputGroupButton
                    type="submit"
                    variant="default"
                    size="icon-sm"
                    className="ml-auto"
                    aria-label="Send message"
                    disabled={!input.trim() || typing}
                  >
                    <ArrowUpIcon />
                  </InputGroupButton>
                </InputGroupAddon>
              </InputGroup>
            </form>
          </div>
        </Card>
      ) : null}
    </>
  );
}

export function LandingPage() {
  return (
    <div className="min-h-svh bg-background text-foreground">
      <SiteHeader />
      <main>
        <Hero />
        <Features />
        <Downloads />
        <Contact />
      </main>
      <Separator />
      <SiteFooter />
      <ChatWidget />
    </div>
  );
}
