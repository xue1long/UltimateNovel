<script setup lang="ts">
/**
 * PreviewIframePool.vue — V1.4 Task 7.3.1
 *
 * LRU pool of 3 iframes for novel preview rendering. Key format uses a
 * null separator: `${projectId}\0${fileName}`.
 *
 * Evicted iframes are parked in an off-screen container (aria-hidden).
 * syncIframeProps diffs attributes — only updates what actually changed.
 *
 * Exports:
 *   <PreviewIframePool>      — provider component (parent of any PooledIframe)
 *   <PooledIframe>           — iframe that attaches to the pool
 */
import { computed, h, onBeforeUnmount, onMounted, provide, ref, watch, type InjectionKey } from "vue";

// ─── Types ────────────────────────────────────────────────────────────────────

interface PoolEntry {
  key: string;
  projectId: string;
  fileName: string;
  element: HTMLIFrameElement;
  lastUsedAt: number;
}

export interface IframeKeepAlivePoolValue {
  attach(key: string, host: HTMLElement, create: () => HTMLIFrameElement): HTMLIFrameElement;
  release(key: string): void;
  evict(key: string): void;
  evictProject(projectId: string, options?: { includeActive?: boolean }): void;
}

export type PooledIframeProps = {
  cacheKey: string;
  src: string;
  style?: Record<string, string | number | undefined>;
  class?: string;
  onLoad?: (event: Event) => void;
};

// ─── Key helpers ──────────────────────────────────────────────────────────────

export function previewIframeKeepAliveKey(projectId: string, fileName: string): string {
  return `${projectId}\0${fileName}`;
}

function parseKeepAliveKey(key: string): { projectId: string; fileName: string } {
  const sep = key.indexOf("\0");
  if (sep < 0) return { projectId: key, fileName: "" };
  return {
    projectId: key.slice(0, sep),
    fileName: key.slice(sep + 1),
  };
}

// ─── Park helper ──────────────────────────────────────────────────────────────

function parkIframeElement(frame: HTMLIFrameElement) {
  frame.onload = null;
  frame.removeAttribute("data-testid");
  frame.setAttribute("data-od-active", "false");
  frame.setAttribute("aria-hidden", "true");
  frame.setAttribute("tabindex", "-1");
}

// ─── Pool injection key ───────────────────────────────────────────────────────

const IframeKeepAlivePoolKey: InjectionKey<IframeKeepAlivePoolValue> = Symbol("iframeKeepAlivePool");

// ─── Pool provider ────────────────────────────────────────────────────────────

const MAX_ENTRIES = 3;

const parkedHost = ref<HTMLDivElement | null>(null);
const poolRevision = ref(0);

provide(IframeKeepAlivePoolKey, (() => {
  const entries = new Map<string, PoolEntry>();
  const activeKeys = new Set<string>();

  const removeEntry = (key: string): boolean => {
    const entry = entries.get(key);
    if (!entry) return false;
    const wasActive = activeKeys.has(key);
    entry.element.remove();
    entries.delete(key);
    activeKeys.delete(key);
    return wasActive;
  };

  const enforceLimit = () => {
    const inactive = Array.from(entries.values())
      .filter((e) => !activeKeys.has(e.key))
      .sort((a, b) => a.lastUsedAt - b.lastUsedAt);
    while (entries.size > MAX_ENTRIES && inactive.length > 0) {
      const evicted = inactive.shift();
      if (!evicted) break;
      removeEntry(evicted.key);
    }
  };

  return {
    attach(key, host, create) {
      let entry = entries.get(key);
      if (!entry) {
        const { projectId, fileName } = parseKeepAliveKey(key);
        entry = { key, projectId, fileName, element: create(), lastUsedAt: Date.now() };
        entries.set(key, entry);
      }
      entry.lastUsedAt = Date.now();
      activeKeys.add(key);
      host.appendChild(entry.element);
      return entry.element;
    },
    release(key) {
      const entry = entries.get(key);
      activeKeys.delete(key);
      if (entry) {
        parkIframeElement(entry.element);
        parkedHost.value?.appendChild(entry.element);
      }
      enforceLimit();
    },
    evict(key) {
      if (removeEntry(key)) poolRevision.value++;
    },
    evictProject(projectId, options) {
      let removedActive = false;
      for (const entry of Array.from(entries.values())) {
        if (
          entry.projectId === projectId &&
          (options?.includeActive || !activeKeys.has(entry.key))
        ) {
          removedActive = removeEntry(entry.key) || removedActive;
        }
      }
      if (removedActive) poolRevision.value++;
    },
  };
})());

// ─── Attribute sync helpers ───────────────────────────────────────────────────

function propNameToAttributeName(name: string): string {
  if (name === "className") return "class";
  if (name === "htmlFor") return "for";
  if (name === "srcDoc") return "srcdoc";
  if (name === "tabIndex") return "tabindex";
  if (name.startsWith("data-") || name.startsWith("aria-")) return name;
  return name.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`).toLowerCase();
}

function setAttribute(frame: HTMLIFrameElement, name: string, value: unknown) {
  if (value == null || value === false) {
    frame.removeAttribute(name);
    return;
  }
  if (value === true) {
    frame.setAttribute(name, "");
    return;
  }
  const next = String(value);
  if (frame.getAttribute(name) !== next) frame.setAttribute(name, next);
}

function syncStyle(
  frame: HTMLIFrameElement,
  style: Record<string, string | number | undefined> | undefined,
  appliedStyleKeys: Set<string>,
) {
  if (!style) {
    frame.removeAttribute("style");
    appliedStyleKeys.clear();
    return;
  }
  for (const key of Array.from(appliedStyleKeys)) {
    if (!(key in style)) {
      frame.style.setProperty(key, "");
      appliedStyleKeys.delete(key);
    }
  }
  for (const [key, value] of Object.entries(style)) {
    const cssKey = key.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`);
    appliedStyleKeys.add(cssKey);
    if (value == null) {
      frame.style.setProperty(cssKey, "");
    } else {
      frame.style.setProperty(cssKey, String(value));
    }
  }
}

function syncIframeProps(
  frame: HTMLIFrameElement,
  props: PooledIframeProps,
  appliedAttributes: Set<string>,
  appliedStyleKeys: Set<string>,
) {
  const nextAttributes = new Set<string>();
  for (const [name, value] of Object.entries(props)) {
    if (
      name === "cacheKey" ||
      name === "src" ||
      name === "style" ||
      name === "children" ||
      name === "dangerouslySetInnerHTML" ||
      name.startsWith("on")
    ) {
      continue;
    }
    const attrName = propNameToAttributeName(name);
    nextAttributes.add(attrName);
    setAttribute(frame, attrName, value);
  }

  for (const prev of Array.from(appliedAttributes)) {
    if (!nextAttributes.has(prev)) frame.removeAttribute(prev);
  }
  appliedAttributes.clear();
  for (const attr of nextAttributes) appliedAttributes.add(attr);

  syncStyle(frame, props.style, appliedStyleKeys);

  if (props.onLoad) {
    frame.onload = (event) => props.onLoad?.(event);
  } else {
    frame.onload = null;
  }
  setAttribute(frame, "src", props.src);
}

// ─── PooledIframe component ───────────────────────────────────────────────────

const PooledIframe = defineComponent({
  name: "PooledIframe",
  props: {
    cacheKey: { type: String, required: true },
    src: { type: String, required: true },
    style: { type: Object, default: () => ({}) },
    class: { type: String, default: "" },
    onLoad: { type: Function, default: null },
  },
  emits: ["load"],
  setup(props, { expose, slots }) {
    const pool = inject(IframeKeepAlivePoolKey)!;
    const hostRef = ref<HTMLDivElement | null>(null);
    const iframeRef = ref<HTMLIFrameElement | null>(null);
    const appliedAttributes = ref(new Set<string>());
    const appliedStyleKeys = ref(new Set<string>());

    onMounted(() => {
      const host = hostRef.value;
      if (!host) return;
      const frame = pool.attach(props.cacheKey, host, () => document.createElement("iframe"));
      iframeRef.value = frame;
      syncIframeProps(
        frame,
        { cacheKey: props.cacheKey, src: props.src, style: props.style, class: props.class, onLoad: props.onLoad as any },
        appliedAttributes.value,
        appliedStyleKeys.value,
      );
    });

    onBeforeUnmount(() => {
      iframeRef.value = null;
      pool.release(props.cacheKey);
    });

    watch(
      () => props.src,
      () => {
        const frame = iframeRef.value;
        if (!frame) return;
        syncIframeProps(
          frame,
          { cacheKey: props.cacheKey, src: props.src, style: props.style, class: props.class, onLoad: props.onLoad as any },
          appliedAttributes.value,
          appliedStyleKeys.value,
        );
      },
    );

    watch(
      () => props.style,
      () => {
        const frame = iframeRef.value;
        if (!frame) return;
        syncIframeProps(
          frame,
          { cacheKey: props.cacheKey, src: props.src, style: props.style, class: props.class, onLoad: props.onLoad as any },
          appliedAttributes.value,
          appliedStyleKeys.value,
        );
      },
      { deep: true },
    );

    expose({ get iframe() { return iframeRef.value; } });

    return () => h("span", { ref: hostRef, class: "pooled-iframe-host" }, slots.default?.());
  },
});

// ─── Composable ───────────────────────────────────────────────────────────────

export function useIframeKeepAlivePool(): IframeKeepAlivePoolValue {
  const pool = inject(IframeKeepAlivePoolKey);
  if (pool) return pool;
  // Fallback: simple single-entry pool when outside provider
  const entries = new Map<string, PoolEntry>();
  const activeKeys = new Set<string>();
  const removeFallback = (key: string) => {
    const entry = entries.get(key);
    if (!entry) return;
    entry.element.remove();
    entries.delete(key);
    activeKeys.delete(key);
  };
  return {
    attach(key, host, create) {
      let entry = entries.get(key);
      if (!entry) {
        const { projectId, fileName } = parseKeepAliveKey(key);
        entry = { key, projectId, fileName, element: create(), lastUsedAt: Date.now() };
        entries.set(key, entry);
      }
      entry.lastUsedAt = Date.now();
      activeKeys.add(key);
      host.appendChild(entry.element);
      return entry.element;
    },
    release(key) { removeFallback(key); },
    evict(key) { removeFallback(key); },
    evictProject(projectId) {
      for (const entry of Array.from(entries.values())) {
        if (entry.projectId === projectId) removeFallback(entry.key);
      }
    },
  };
}
</script>

<template>
  <div class="preview-iframe-pool-provider">
    <slot />
    <!-- Parked iframes live off-screen -->
    <div
      ref="parkedHost"
      class="iframe-keep-alive-pool"
      aria-hidden="true"
      style="position:fixed;left:-9999px;top:-9999px;pointer-events:none"
    />
  </div>
</template>

<script lang="ts">
export { PooledIframe };
</script>