from frappe.model.document import Document


class Patient(Document):
	"""Bệnh nhân của lần quét sử dụng T8 (FEAT-104, A-167 P7; FR-M9-37). Luật ở `reprocessing.patients`."""

	def onload(self):
		from tracecore.reprocessing import patients

		self.set_onload("store_patient_name", patients.store_names())

	def validate(self):
		from tracecore.reprocessing import patients

		patients.validate(self)
