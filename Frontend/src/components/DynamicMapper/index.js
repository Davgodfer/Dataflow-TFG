import React, { useState, useCallback } from "react";
import {
  Box,
  Stepper,
  Step,
  StepLabel,
  Button,
  Paper,
} from "@mui/material";
import useIngestionApi from "./hooks/useIngestionApi";
import Step0FileUpload from "./steps/Step0FileUpload";
import Step1SchemaDefine from "./steps/Step1SchemaDefine";
import Step2ValidationRules from "./steps/Step2ValidationRules";
import Step3ValidationPreview from "./steps/Step3ValidationPreview";
import Step4ImportProgress from "./steps/Step4ImportProgress";

const STEP_LABELS = [
  "Subir fichero",
  "Definir esquema",
  "Definir validaciones",
  "Validar datos",
  "Importar",
];

export default function DynamicMapper() {
  const {
    uploadPreview,
    submitJob,
    fetchJobStatus,
    linkJobToSchema,
    fetchTemplateFields,
    fetchValidationRules,
    createValidationRule,
    updateValidationRule,
    deleteValidationRule,
    fetchCrossRules,
    createCrossRule,
    updateCrossRule,
    deleteCrossRule,
    fetchConditionalRules,
    createConditionalRule,
    updateConditionalRule,
    deleteConditionalRule,
  } = useIngestionApi();

  const [activeStep, setActiveStep]             = useState(0);
  const [previewData, setPreviewData]           = useState(null);   // from Step 0
  const [selectedSchema, setSelectedSchema]     = useState(null);   // from Step 1
  const [columnMapping, setColumnMapping]       = useState({});     // from Step 1
  const [validationResult, setValidationResult] = useState(null);   // from Step 3

  // Step 0: file uploaded → preview ready
  const handlePreviewReady = useCallback((data) => {
    setPreviewData(data);
    setSelectedSchema(null);
    setColumnMapping({});
    setValidationResult(null);
  }, []);

  // Step 1: schema created/selected AND job linked
  const handleSchemaLinked = useCallback((schema, mapping) => {
    setSelectedSchema(schema);
    setColumnMapping(mapping);
    setValidationResult(null);
  }, []);

  // Step 3: dry-run done
  const handleValidationDone = useCallback((data) => setValidationResult(data), []);

  const canAdvance = () => {
    if (activeStep === 0) return !!previewData;
    if (activeStep === 1) return !!selectedSchema;
    // Step 2 (validation rules) is always skippable — canAdvance is controlled by the step itself
    if (activeStep === 2) return true;
    if (activeStep === 3) return !!validationResult;
    return false;
  };

  const handleNext = () => setActiveStep((s) => Math.min(s + 1, STEP_LABELS.length - 1));
  const handleBack = () => setActiveStep((s) => Math.max(s - 1, 0));

  const uploadPreviewNoSchema = useCallback(
    (file) => uploadPreview(file, undefined),
    [uploadPreview]
  );

  const renderStep = () => {
    switch (activeStep) {
      case 0:
        return (
          <Step0FileUpload
            uploadPreview={uploadPreviewNoSchema}
            onPreviewReady={handlePreviewReady}
            previewData={previewData}
          />
        );
      case 1:
        return (
          <Step1SchemaDefine
            detectedHeaders={previewData?.detected_headers || []}
            typeHints={previewData?.type_hints || {}}
            jobId={previewData?.job_id}
            onSchemaLinked={handleSchemaLinked}
            linkJobToSchema={linkJobToSchema}
          />
        );
      case 2:
        return (
          <Step2ValidationRules
            selectedSchema={selectedSchema}
            fetchFields={fetchTemplateFields}
            fetchRules={fetchValidationRules}
            createRule={createValidationRule}
            updateRule={updateValidationRule}
            deleteRule={deleteValidationRule}
            fetchCrossRules={fetchCrossRules}
            createCrossRule={createCrossRule}
            updateCrossRule={updateCrossRule}
            deleteCrossRule={deleteCrossRule}
            fetchConditionalRules={fetchConditionalRules}
            createConditionalRule={createConditionalRule}
            updateConditionalRule={updateConditionalRule}
            deleteConditionalRule={deleteConditionalRule}
            onSkip={handleNext}
          />
        );
      case 3:
        return (
          <Step3ValidationPreview
            jobId={previewData?.job_id}
            columnMapping={columnMapping}
            submitJob={submitJob}
            fetchJobStatus={fetchJobStatus}
            validationResult={validationResult}
            onValidationDone={handleValidationDone}
          />
        );
      case 4:
        return (
          <Step4ImportProgress
            jobId={previewData?.job_id}
            columnMapping={columnMapping}
            submitJob={submitJob}
            fetchJobStatus={fetchJobStatus}
          />
        );
      default:
        return null;
    }
  };

  return (
    <Box>
      <Stepper activeStep={activeStep} sx={{ mb: 4 }}>
        {STEP_LABELS.map((label) => (
          <Step key={label}><StepLabel>{label}</StepLabel></Step>
        ))}
      </Stepper>

      <Paper sx={{ p: 3, mb: 3 }}>{renderStep()}</Paper>

      <Box sx={{ display: "flex", justifyContent: "space-between" }}>
        <Button disabled={activeStep === 0} onClick={handleBack} variant="outlined">
          Atrás
        </Button>
        {/* On step 2, the "Siguiente" button is shown but "Saltar" is inside the component */}
        {activeStep < STEP_LABELS.length - 1 && activeStep !== 2 && (
          <Button variant="contained" onClick={handleNext} disabled={!canAdvance()}>
            Siguiente
          </Button>
        )}
        {/* On step 2: show Siguiente to advance after reviewing (skip is inside Step2) */}
        {activeStep === 2 && (
          <Button variant="contained" onClick={handleNext}>
            Siguiente
          </Button>
        )}
      </Box>
    </Box>
  );
}
