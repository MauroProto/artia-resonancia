class InvalidStudy(ValueError):
    """Motivo de rechazo que puede mostrarse sin incluir datos del estudio."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code
