namespace Fhir.Choice;

/// <summary>
/// Observation.value[x] in FHIR R4: exactly one of eleven types. The same list applies to
/// Observation.component.value[x].
/// </summary>
public union ObservationValue(
    Quantity, CodeableConcept, string, bool, int, Range, Ratio, SampledData, FhirTime, FhirDateTime, Period);

/// <summary>MedicationRequest.medication[x] in FHIR R4: a coded medication, or a reference to a Medication resource.</summary>
public union Medication(CodeableConcept, Reference);

/// <summary>
/// Marks a property whose JSON name is this prefix followed by the type of the value it holds:
/// [FhirChoice("value")] is written as valueQuantity, valueString, valueBoolean and so on.
/// </summary>
[AttributeUsage(AttributeTargets.Property)]
public sealed class FhirChoiceAttribute(string name) : Attribute
{
    public string Name { get; } = name;
}

public static class Describe
{
    /// <summary>
    /// No default arm. If a later FHIR release adds a type to the union, this stops compiling (CS8509 is an error
    /// in this sample) until someone decides what the new type means here.
    /// </summary>
    public static string Value(ObservationValue value) => value switch
    {
        Quantity q => $"{q.Comparator}{q.Value} {q.Unit ?? q.Code}".Trim(),
        CodeableConcept c => c.Text ?? c.Coding?.FirstOrDefault()?.Display ?? c.Coding?.FirstOrDefault()?.Code ?? "(coded)",
        string s => s,
        bool b => b ? "true" : "false",
        int n => n.ToString(System.Globalization.CultureInfo.InvariantCulture),
        Range r => $"{r.Low?.Value} to {r.High?.Value} {r.High?.Unit ?? r.Low?.Unit}".Trim(),
        Ratio r => $"{r.Numerator?.Value} : {r.Denominator?.Value}",
        SampledData d => $"{d.Dimensions} dimension(s) of sampled data",
        FhirTime t => t.Text,
        FhirDateTime d => d.Text,
        Period p => $"{p.Start} to {p.End}",
        null => "(no value)",
    };

    public static string Name(Medication medication) => medication switch
    {
        CodeableConcept c => c.Text ?? c.Coding?.FirstOrDefault()?.Display ?? "(coded)",
        Reference r => r.Display ?? r.Target ?? "(reference)",
        null => "(no medication)",
    };

    /// <summary>The FHIR type name of what a choice holds, or null when it holds nothing.</summary>
    public static string? TypeName(object? held) => held is null ? null : FhirJson.TypeNames.GetValueOrDefault(held.GetType());
}
