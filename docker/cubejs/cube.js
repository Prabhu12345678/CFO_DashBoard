// Cube.js configuration for CFO Dashboard
// Open-source semantic layer on top of PostgreSQL

const { createRequire } = require('node:module');

// Cube's gateway uses GraphQL 15. The patched scalar package uses GraphQL 16 or
// 17, so Nexus needs the DateTime scalar constructed with the gateway's type.
const gatewayRequire = createRequire(require.resolve('@cubejs-backend/api-gateway'));
const scalarsPath = gatewayRequire.resolve('graphql-scalars');
const scalars = gatewayRequire('graphql-scalars');
const { GraphQLScalarType } = gatewayRequire('graphql');
if (!(scalars.DateTimeResolver instanceof GraphQLScalarType)) {
  require.cache[scalarsPath].exports = {
    ...scalars,
    DateTimeResolver: new GraphQLScalarType(scalars.DateTimeResolver.toConfig()),
  };
}

const CubejsServer = require('@cubejs-backend/server');
const PostgresDriver = require('@cubejs-backend/postgres-driver');
const jwt = require('jsonwebtoken');

const apiSecret = process.env.CUBEJS_API_SECRET || 'cfo-dashboard-secret-key-change-in-production';
if (!process.env.PORT && process.env.CUBEJS_PORT) {
  process.env.PORT = process.env.CUBEJS_PORT;
}
if (!process.env.CUBEJS_DB_TYPE) {
  process.env.CUBEJS_DB_TYPE = 'postgres';
}

const config = {
  // Use in-memory cache/queue driver when standalone without Cube Store
  cacheAndQueueDriver: process.env.CUBEJS_CACHE_AND_QUEUE_DRIVER || 'memory',

  // Database configuration (Cube.js >= 1.7 uses CUBEJS_DB_TYPE or driverFactory returning DriverConfig)
  driverFactory: () => new PostgresDriver({
    host: process.env.POSTGRES_HOST || 'postgres',
    port: Number(process.env.POSTGRES_PORT || 5432),
    database: process.env.POSTGRES_DB || 'cfo_dashboard',
    user: process.env.POSTGRES_USER || 'cfo_user',
    password: process.env.POSTGRES_PASSWORD || 'cfo_password',
    maxPoolSize: 10,
  }),

  // Cube.js API configuration
  apiSecret,
  schemaPath: 'schema',

  // Accept either raw API secret (used by internal clients/curl) or signed JWT
  checkAuth: async (ctx, authorization) => {
    if (!authorization) {
      throw new Error('Authorization header is required');
    }
    const token = authorization.startsWith('Bearer ')
      ? authorization.slice(7).trim()
      : authorization.trim();

    if (token === apiSecret) {
      return { security_context: {} };
    }

    try {
      const decoded = jwt.verify(token, apiSecret);
      return { security_context: decoded };
    } catch (err) {
      throw new Error('Invalid authorization token');
    }
  },

  // Row-level & multi-tenant security enforcement from JWT securityContext
  queryRewrite: (query, { securityContext }) => {
    const ctx = securityContext || {};
    const filters = Array.isArray(query.filters) ? [...query.filters] : [];

    const hasView = (prefix) =>
      [...(query.measures || []), ...(query.dimensions || [])].some((m) =>
        typeof m === 'string' && m.startsWith(`${prefix}.`)
      );

    const viewPrefix = hasView('PortfolioPerformanceView')
      ? 'PortfolioPerformanceView'
      : hasView('PolicyVarianceView')
      ? 'PolicyVarianceView'
      : hasView('BudgetPlanningView')
      ? 'BudgetPlanningView'
      : hasView('ForecastTrackingView')
      ? 'ForecastTrackingView'
      : hasView('BalanceSheetSolvencyView')
      ? 'BalanceSheetSolvencyView'
      : hasView('EnterpriseVarianceView')
      ? 'EnterpriseVarianceView'
      : null;

    if (ctx.businessLine) {
      const values = Array.isArray(ctx.businessLine) ? ctx.businessLine : [String(ctx.businessLine)];
      filters.push({
        member: viewPrefix ? `${viewPrefix}.businessLineName` : 'BusinessLine.businessLineName',
        operator: 'equals',
        values,
      });
    }

    if (ctx.country) {
      const values = Array.isArray(ctx.country) ? ctx.country : [String(ctx.country)];
      filters.push({
        member: viewPrefix ? `${viewPrefix}.countryName` : 'Country.countryName',
        operator: 'equals',
        values,
      });
    }

    if (ctx.customerName && viewPrefix !== 'BalanceSheetSolvencyView') {
      const values = Array.isArray(ctx.customerName) ? ctx.customerName : [String(ctx.customerName)];
      filters.push({
        member: viewPrefix ? `${viewPrefix}.customerName` : 'Customer.customerName',
        operator: 'equals',
        values,
      });
    }

    return {
      ...query,
      filters,
    };
  },

  // Development mode
  devServer: process.env.NODE_ENV !== 'production',

  // WebSockets for real-time updates
  webSockets: true,

  // Scheduled refresh (disabled unless Cube Store external pre-aggregations are configured)
  scheduledRefreshTimer: false,

  // Logger
  logger: (msg, params) => {
    console.log(`[Cube.js] ${msg}`, params || '');
  },

  // HTTP / CORS
  http: {
    cors: {
      origin: '*',
      credentials: true,
    },
  },

  // Disable telemetry
  telemetry: false,
};

module.exports = config;

if (require.main === module) {
  const server = new CubejsServer(config);
  server.listen()
    .then(({ port, version }) => {
      console.log(`🚀 Cube.js server (${version}) is listening on port ${port}`);
    })
    .catch((err) => {
      console.error('Fatal error starting Cube.js server:', err);
      process.exit(1);
    });
}
