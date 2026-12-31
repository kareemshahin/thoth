# How thoth works, step by step

The [architecture diagram](../README.md#architecture) shows the parts. These show what happens, in order, when they work together. Any PR that changes one of these flows updates its diagram.

## Loading docs

Runs when you call `thoth ingest`. It makes the database match the folder, and only processes pages that changed.

```mermaid
sequenceDiagram
    actor you as You
    participant ingest as thoth ingest
    participant db as Postgres
    participant gateway as LiteLLM
    participant ollama as Ollama

    you->>ingest: docs folder
    ingest->>ingest: Read every Markdown page and hash it
    ingest->>db: Which pages do you have?
    db-->>ingest: Pages and their hashes
    ingest->>ingest: Split new and changed pages into chunks
    loop Up to 64 chunks at a time
        ingest->>gateway: Embed these chunks
        gateway->>ollama: Embed these chunks
        ollama-->>gateway: Vectors
        gateway-->>ingest: Vectors
    end
    alt Normal run
        ingest->>db: Save the new chunks
        ingest->>db: Delete chunks of changed and removed pages
    else With --rebuild
        ingest->>db: Save every page's chunks in a new table
        ingest->>db: Swap it with the old table
    end
    ingest-->>you: Pages added, changed, removed, and unchanged
```

- **Nothing is written until every chunk has its vector, and old chunks go last.** A failed run never leaves a page missing, and running it again finishes the job.
- **`--rebuild` processes every page,** even unchanged ones. It uses a new table because another embedding model's vectors can differ in size.

## Asking a question

Runs for every message in the chat window, or any other client. This shows a streamed reply.

```mermaid
sequenceDiagram
    actor you as You
    participant webui as Open WebUI
    participant thoth as thoth
    participant gateway as LiteLLM
    participant ollama as Ollama
    participant db as Postgres

    you->>webui: Question
    webui->>thoth: The whole conversation
    Note over thoth,db: Find the sources
    thoth->>gateway: Embed the last two questions
    gateway->>ollama: Embed
    ollama-->>gateway: Vector
    gateway-->>thoth: Vector
    thoth->>db: Which chunks are closest?
    db-->>thoth: The 10 closest, or your own limit
    thoth->>thoth: Number their pages, add them and the instructions
    Note over webui,ollama: Write the answer
    thoth->>gateway: Prepared conversation
    gateway->>ollama: Prepared conversation
    loop Until it's done
        ollama-->>gateway: A few words
        gateway-->>thoth: A few words
        thoth-->>webui: A few words
        webui-->>you: A few words
    end
    thoth-->>webui: List of the pages it cited
    webui-->>you: List of the pages it cited
```

- **The last two questions are searched together,** so a follow-up like "How long does it take?" still finds the right page.
- **The model only writes numbers like [1].** thoth turns them into the list of pages, so a page name can't be made up.
- **If you hang up, the model stops.** thoth closes its connection to LiteLLM, which closes its own to Ollama. This works at any point, even before the first words arrive.
- **Without streaming,** the steps are the same, but the answer and its sources arrive together.
- **`/debug/retrieve`** runs only the "Find the sources" part, and returns the chunks.
