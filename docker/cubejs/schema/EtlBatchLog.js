// ETL Batch Log Cube for CFO Dashboard Data Pipeline Observability

cube(`EtlBatchLog`, {
  title: `ETL Batch Audit Log`,
  description: `Operational data pipeline audit cube tracking scheduler runs, batch types, execution status, and record counts processed across Budget, Forecast, Variance, and Balance Sheet loads.`,
  sql: `SELECT * FROM public.etl_batch_log`,

  measures: {
    batchCount: {
      type: `count`,
      title: `Batch Count`,
      description: `Total number of ETL batch execution runs.`
    },
    totalRecordsProcessed: {
      sql: `records_processed`,
      type: `sum`,
      title: `Records Processed`,
      description: `Total number of warehouse records evaluated across ETL batches.`
    },
    totalRecordsInserted: {
      sql: `records_inserted`,
      type: `sum`,
      title: `Records Inserted`,
      description: `Total number of newly inserted records across ETL batches.`
    },
    totalRecordsUpdated: {
      sql: `records_updated`,
      type: `sum`,
      title: `Records Updated`,
      description: `Total number of updated records across ETL batches.`
    },
    totalRecordsDeleted: {
      sql: `records_deleted`,
      type: `sum`,
      title: `Records Deleted`,
      description: `Total number of deleted records across ETL batches.`
    }
  },

  dimensions: {
    batchId: {
      sql: `batch_id`,
      type: `string`,
      primaryKey: true,
      title: `Batch ID`,
      description: `Unique identifier of the ETL batch execution.`
    },
    batchType: {
      sql: `batch_type`,
      type: `string`,
      title: `Batch Type`,
      description: `Category of pipeline job (DIMENSION, BUDGET, FORECAST, VARIANCE, FULL_REFRESH).`
    },
    status: {
      sql: `status`,
      type: `string`,
      title: `Status`,
      description: `Execution status of the batch (STARTED, RUNNING, COMPLETED, FAILED).`
    },
    triggeredBy: {
      sql: `triggered_by`,
      type: `string`,
      title: `Triggered By`,
      description: `Trigger origin of the ETL run (SCHEDULER, MANUAL, API).`
    },
    errorMessage: {
      sql: `error_message`,
      type: `string`,
      title: `Error Message`,
      description: `Failure diagnostic message if the batch failed.`
    },
    startTime: {
      sql: `start_time`,
      type: `time`,
      title: `Start Time`,
      description: `Timestamp when the ETL batch execution began.`
    },
    endTime: {
      sql: `end_time`,
      type: `time`,
      title: `End Time`,
      description: `Timestamp when the ETL batch execution finished.`
    }
  },

  segments: {
    completedBatches: {
      sql: `${CUBE}.status = 'COMPLETED'`
    },
    failedBatches: {
      sql: `${CUBE}.status = 'FAILED'`
    }
  }
});
