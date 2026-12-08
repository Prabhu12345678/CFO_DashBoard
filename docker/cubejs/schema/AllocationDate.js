// Allocation Date Dimension Cube for CFO Dashboard

cube(`AllocationDate`, {
  title: `Allocation Date`,
  description: `Accounting allocation timing dimension distinguishing Accrual, Cash, Provision, and Deferral recognition schedules.`,
  sql: `SELECT * FROM public.dim_allocation_date`,

  measures: {
    recordCount: {
      type: `count`,
      title: `Allocation Date Count`,
      description: `Number of allocation date entries.`
    }
  },

  dimensions: {
    allocDateKey: {
      sql: `alloc_date_id`,
      type: `number`,
      primaryKey: true,
      shown: false,
      title: `Allocation Date Key`,
      description: `Surrogate primary key identifying the allocation date record.`
    },
    allocationType: {
      sql: `allocation_type`,
      type: `string`,
      title: `Allocation Type`,
      description: `Basis of recognition (Accrual, Cash, Provision, Deferral).`
    },
    allocationPeriod: {
      sql: `allocation_period`,
      type: `string`,
      title: `Allocation Period`,
      description: `Recognition cadence (Monthly, Quarterly, Annual).`
    }
  }
});
