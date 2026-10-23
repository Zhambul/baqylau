// Copyright (c) 2026 Zhambyl Yermagambet
// Read account limits with the credential owned by the native server.
const usageContract = {
  id: "baqylau",
  methods: {
    usage: {
      input: { type: "object", additionalProperties: false },
      output: { type: "object" },
      errors: {},
    },
    models: {
      input: { type: "object", additionalProperties: false },
      output: { type: "object" },
      errors: {},
    },
  },
  events: {},
};

export async function registerUsage(context) {
  return context.rpc.register(usageContract, {
    models: async () => {
      const catalog = await context.catalog.model.list({});
      return { models: catalog.data
        .filter((model) => model.providerID === "opencode-go" && model.enabled)
        .map(({ id, name, variants }) => ({ id, name, variants: variants.map(({ id }) => ({ id })) })) };
    },
    usage: async () => {
      // The Go provider names the integration that signs its model calls. Its
      // headers select the workspace of that sign-in.
      const provider = (await context.catalog.provider.get({ providerID: "opencode-go" })).data;
      const connection = provider ? await context.integration.connection.active(provider.integrationID) : undefined;
      const credential = connection ? await context.integration.connection.resolve(connection) : undefined;
      const token = credential?.type === "oauth" ? credential.access : credential?.key;
      if (!token) return { status: 401 };
      const response = await fetch("https://opencode.ai/zen/go/v1/usage", {
        headers: { ...provider.headers, Authorization: `Bearer ${token}` },
        signal: AbortSignal.timeout(10000),
      });
      if (!response.ok) return { status: response.status };
      const result = await response.json();
      return { status: response.status, usage: result.usage };
    },
  });
}
