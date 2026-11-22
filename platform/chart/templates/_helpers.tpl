{{- define "golden.labels" -}}
team: {{ required "identity.team is required" .Values.identity.team | quote }}
service: {{ required "identity.service is required" .Values.identity.service | quote }}
env: {{ required "identity.env is required" .Values.identity.env | quote }}
ai_workload_type: {{ required "identity.ai_workload_type is required" .Values.identity.ai_workload_type | quote }}
{{- end }}

{{- define "golden.env" -}}
- name: DATABASE_URL
  valueFrom:
    secretKeyRef: {name: {{ .Values.databaseSecret }}, key: DATABASE_URL}
- name: TEAM
  value: {{ .Values.identity.team | quote }}
- name: SERVICE
  value: {{ .Values.identity.service | quote }}
- name: APP_ENV
  value: {{ .Values.identity.env | quote }}
- name: AI_WORKLOAD_TYPE
  value: {{ .Values.identity.ai_workload_type | quote }}
{{- end }}
