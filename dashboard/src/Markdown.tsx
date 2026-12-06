import { Fragment } from "react";

interface Block {
  kind: "h1" | "h2" | "p" | "ul" | "ol";
  lines: string[];
}

const HEADING = /^(#{1,2}) (.*)$/;
const NUMBERED = /^\d+\. (.*)$/;
const BULLET = /^- (.*)$/;

function parse(text: string): Block[] {
  const blocks: Block[] = [];
  let list: Block | null = null;
  const add = (kind: Block["kind"], line: string) => {
    if (list?.kind === kind) list.lines.push(line);
    else {
      list = { kind, lines: [line] };
      blocks.push(list);
    }
  };
  for (const line of text.split("\n")) {
    const heading = HEADING.exec(line);
    const numbered = NUMBERED.exec(line);
    const bullet = BULLET.exec(line);
    if (!line.trim()) list = null;
    else if (heading) {
      list = null;
      blocks.push({
        kind: heading[1] === "#" ? "h1" : "h2",
        lines: [heading[2]],
      });
    } else if (numbered) add("ol", numbered[1]);
    else if (bullet) add("ul", bullet[1]);
    else {
      list = null;
      blocks.push({ kind: "p", lines: [line] });
    }
  }
  return blocks;
}

function Inline({ text }: Readonly<{ text: string }>) {
  const parts = text.split(/(`[^`]+`|\*\*[^*]+\*\*)/);
  return parts.map((part, index) => {
    if (part.startsWith("`"))
      return <code key={index}>{part.slice(1, -1)}</code>;
    if (part.startsWith("**"))
      return <strong key={index}>{part.slice(2, -2)}</strong>;
    return <Fragment key={index}>{part}</Fragment>;
  });
}

function Lines({ block }: Readonly<{ block: Block }>) {
  return block.lines.map((line, index) => (
    <li key={index}>
      <Inline text={line} />
    </li>
  ));
}

/** Shows markdown as headings, paragraphs and lists. */
export function Markdown({ text }: Readonly<{ text: string }>) {
  return parse(text).map((block, index) => {
    const line = block.lines[0] ?? "";
    switch (block.kind) {
      case "h1":
        return <h1 key={index}>{line}</h1>;
      case "h2":
        return <h2 key={index}>{line}</h2>;
      case "ol":
        return (
          <ol key={index}>
            <Lines block={block} />
          </ol>
        );
      case "ul":
        return (
          <ul key={index}>
            <Lines block={block} />
          </ul>
        );
      default:
        return (
          <p key={index}>
            <Inline text={line} />
          </p>
        );
    }
  });
}
