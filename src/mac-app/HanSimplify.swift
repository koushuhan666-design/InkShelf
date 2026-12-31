import Foundation
let input=CommandLine.arguments.dropFirst().joined(separator:" ")
print(input.applyingTransform(StringTransform("Traditional-Simplified"),reverse:false) ?? input)
