namespace Fhir.Choice;

public sealed class ObservationComponent : Element
{
    public CodeableConcept? Code { get; set; }

    [FhirChoice("value")]
    public ObservationValue? Value { get; set; }
}

public sealed class Observation : Element
{
    public string ResourceType { get; set; } = "Observation";
    public string? Id { get; set; }
    public string? Status { get; set; }
    public CodeableConcept? Code { get; set; }
    public Reference? Subject { get; set; }

    [FhirChoice("value")]
    public ObservationValue? Value { get; set; }

    public List<ObservationComponent>? Component { get; set; }
}

public sealed class MedicationRequest : Element
{
    public string ResourceType { get; set; } = "MedicationRequest";
    public string? Id { get; set; }
    public string? Status { get; set; }
    public string? Intent { get; set; }

    [FhirChoice("medication")]
    public Medication? Medication { get; set; }

    public Reference? Subject { get; set; }
}
