{{- define "tca.labels" -}}
app.kubernetes.io/name: travel-claim-agents
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}

{{- define "tca.env" -}}
- name: TEMPORAL_ADDRESS
  value: {{ .Values.temporal.address | quote }}
- name: TEMPORAL_NAMESPACE
  value: {{ .Values.temporal.namespace | quote }}
- name: AZURE_OPENAI_ENDPOINT
  value: {{ .Values.azure.openaiEndpoint | quote }}
- name: TCA_MODEL_SMALL
  value: {{ .Values.models.small | quote }}
- name: TCA_MODEL_LARGE
  value: {{ .Values.models.large | quote }}
- name: PYDANTIC_AI_NO_BANNER
  value: "1"
- name: DATABASE_URL
  valueFrom:
    secretKeyRef:
      name: tca-secrets
      key: database-url
{{- end }}
